import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from protonrun.cli.graphics import wrap
from protonrun.core.executables import Executable
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, LaunchSettings
from protonrun.graphics.components import Components
from protonrun.graphics.contracts import contracts
from protonrun.graphics.display import Display, display
from protonrun.graphics.resolver import Host, report, resolve
from protonrun.graphics.vulkan import parse_summary
from protonrun.launch import direct, umu
from protonrun.proton.discovery import validate_installation

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = """Vulkan Instance Version: 1.4.328
VK_LAYER_MANGOHUD_overlay (MangoHud)
GPU0:
  vendorID = 0x1002
  deviceID = 0x744c
  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
  driverID = DRIVER_ID_MESA_RADV
"""


@pytest.fixture
def graphics_host() -> Host:
    wayland = Capability(State.SUPPORTED, "fixture socket")
    unknown = Capability(State.UNKNOWN, "unverified")
    return Host(
        (),
        parse_summary(SUMMARY),
        Display("wayland", wayland, unknown, unknown),
        Components("/tools/mangohud", "/tools/gamemoderun", "/tools/gamescope"),
    )


def add_contracts(path: Path) -> None:
    script = path / "proton"
    script.write_text(
        script.read_text()
        + "def graphics_contracts(self):\n"
        + '    self.check_environment("PROTON_ENABLE_WAYLAND", "wayland")\n'
        + '    self.check_environment("PROTON_ENABLE_HDR", "hdr")\n'
        + '    if not self.check_environment("PROTON_USE_WINED3D", "wined3d"):\n'
        + '        self.check_environment("PROTON_USE_WINED3D11", "wined3d")\n'
        + '    self.check_environment("PROTON_NO_ESYNC", "noesync")\n'
        + '    self.check_environment("PROTON_NO_FSYNC", "nofsync")\n'
        + '    self.check_environment("PROTON_NO_NTSYNC", "nontsync")\n'
    )


def test_known_proton_options_and_experimental_hdr(
    graphics_host: Host, ge_proton_11_17: Path
) -> None:
    add_contracts(ge_proton_11_17)
    installation = validate_installation(ge_proton_11_17)
    options = GraphicsSettings(
        (
            ("hdr", "experimental"),
            ("wayland", "on"),
            ("wined3d", "off"),
            ("dxvk_hud", "fps"),
            ("dxvk_fps", "60"),
            ("vkd3d_cache", "off"),
            ("shader_cache", "off"),
            ("esync", "off"),
            ("fsync", "off"),
            ("ntsync", "off"),
        )
    )
    result = resolve(graphics_host, installation, Backend.UMU, options, set())
    assert dict(result.environment.entries) == {
        "PROTON_ENABLE_HDR": "1",
        "PROTON_ENABLE_WAYLAND": "1",
        "PROTON_USE_WINED3D": "0",
        "DXVK_HUD": "fps",
        "DXVK_CONFIG": "dxgi.maxFrameRate=60;d3d9.maxFrameRate=60",
        "VKD3D_SHADER_CACHE_PATH": "0",
        "MESA_SHADER_CACHE_DISABLE": "true",
        "PROTON_NO_ESYNC": "1",
        "PROTON_NO_FSYNC": "1",
        "PROTON_NO_NTSYNC": "1",
    }
    with pytest.raises(ValueError, match="native Wayland"):
        resolve(
            graphics_host,
            installation,
            Backend.UMU,
            GraphicsSettings((("hdr", "experimental"),)),
            set(),
        )


@pytest.mark.parametrize(
    ("entries", "occupied", "reason"),
    [
        ((("gpu", "0000:03:00.0"),), {"DRI_PRIME"}, "conflicts"),
        ((("gpu", "0000:03:00.0"),), set(), "absent"),
        ((("wayland", "on"),), set(), "no PROTON_ENABLE_WAYLAND contract"),
        ((("dxvk_hud", "fps"),), {"DXVK_HUD"}, "conflicts"),
        ((("gamescope", "on"), ("gamemode", "on")), set(), "clears GameMode preload"),
        ((("gamescope", "on"), ("mangohud", "on")), set(), "executable missing"),
    ],
)
def test_invalid_graphics_requests_fail_before_launch(
    graphics_host: Host,
    proton_tree: Path,
    entries: tuple[tuple[str, str], ...],
    occupied: set[str],
    reason: str,
) -> None:
    if entries[0][0] == "dxvk_hud":
        add_contracts(proton_tree)
    with pytest.raises(ValueError, match=reason):
        resolve(
            graphics_host,
            validate_installation(proton_tree),
            Backend.UMU,
            GraphicsSettings(entries),
            occupied,
        )


@pytest.mark.parametrize("name", ["mangohud", "gamemode", "gamescope"])
def test_optional_components_do_not_silently_downgrade(
    graphics_host: Host, proton_tree: Path, name: str
) -> None:
    host = Host(graphics_host.gpus, graphics_host.vulkan, graphics_host.display, Components())
    with pytest.raises(ValueError, match="missing from PATH"):
        resolve(
            host,
            validate_installation(proton_tree),
            Backend.DIRECT,
            GraphicsSettings(((name, "on"),)),
            set(),
        )


def test_wrappers_preserve_backend_contracts_and_argument_boundaries(
    graphics_host: Host, proton_tree: Path, tmp_path: Path
) -> None:
    launcher = tmp_path / "umu-run"
    launcher.touch()
    launcher.chmod(0o700)
    (tmp_path / "steam.sh").touch()
    executable = Executable.identify(tmp_path / "test with spaces.exe")
    paths = PrefixPaths(tmp_path / "compat", tmp_path / "compat/pfx")
    installation = validate_installation(proton_tree)
    environment = {"PATH": str(tmp_path) + os.pathsep + os.defpath}
    settings = LaunchSettings(arguments=("with spaces", ";", ""))
    options = GraphicsSettings((("gamescope", "on"), ("gamemode", "on")))
    graphics = resolve(graphics_host, installation, Backend.DIRECT, options, set())
    command = wrap(
        direct.plan(executable, settings, installation, paths, environment, tmp_path), graphics
    )
    assert command.arguments == (
        "/tools/gamescope",
        "--",
        "/tools/gamemoderun",
        str(installation.executable),
        "waitforexitandrun",
        str(executable.path),
        "with spaces",
        ";",
        "",
    )
    assert command.environment["STEAM_COMPAT_DATA_PATH"] == str(paths.compatibility_root)

    options = GraphicsSettings((("mangohud", "on"), ("gamemode", "on")))
    graphics = resolve(graphics_host, installation, Backend.UMU, options, set())
    command = wrap(
        umu.plan(
            executable, settings, installation, paths, environment, graphics=graphics.environment
        ),
        graphics,
    )
    assert command.arguments == (
        "/tools/gamemoderun",
        str(launcher),
        str(executable.path),
        "with spaces",
        ";",
        "",
    )
    assert command.environment["MANGOHUD"] == "1"
    assert command.environment["WINEPREFIX"] == str(paths.compatibility_root)


def test_source_plan_redacts_values_and_does_not_prepare_prefix(
    ge_proton_11_17: Path, tmp_path: Path
) -> None:
    executable = tmp_path / "game.exe"
    executable.touch()
    launcher = tmp_path / "umu-run"
    launcher.write_text("#!/bin/sh\nexit 59\n")
    launcher.chmod(0o700)
    state = tmp_path / "state"
    command = [
        sys.executable,
        "-S",
        "-m",
        "protonrun.cli",
        "launch",
        "--isolated",
        "--plan",
        "--proton",
        str(ge_proton_11_17),
        "--env",
        "TOKEN=private-value",
        str(executable),
        "--",
        "private-argument",
    ]
    env = {
        "HOME": str(tmp_path),
        "XDG_STATE_HOME": str(state),
        "PATH": str(tmp_path),
        "PYTHONPATH": str(ROOT / "src"),
    }
    output = subprocess.check_output(command, cwd=ROOT, env=env, text=True, timeout=15)
    data = json.loads(output)
    assert data["selected_gpu"] == "auto"
    assert "TOKEN" in data["environment_names"]
    assert "private-value" not in output and "private-argument" not in output
    assert not state.exists()


def test_valve_and_unknown_builds_are_scoped(graphics_host: Host, proton_tree: Path) -> None:
    add_contracts(proton_tree)
    (proton_tree / "version").write_text("1760000000 Proton 10.0-9\n")
    installation = validate_installation(proton_tree)
    esync = GraphicsSettings((("esync", "off"),))
    result = resolve(graphics_host, installation, Backend.DIRECT, esync, set())
    assert dict(result.environment.entries) == {"PROTON_NO_ESYNC": "1"}
    with pytest.raises(ValueError, match="unverified"):
        resolve(
            graphics_host,
            installation,
            Backend.DIRECT,
            GraphicsSettings((("wayland", "on"),)),
            set(),
        )
    with pytest.raises(ValueError, match="unverified"):
        resolve(
            graphics_host, replace(installation, version="Proton 12.0"), Backend.UMU, esync, set()
        )


def test_umu_gamemode_in_existing_gamescope_session(
    graphics_host: Host,
    proton_tree: Path,
) -> None:
    host = replace(graphics_host, display=replace(graphics_host.display, gamescope_session=True))
    with pytest.raises(ValueError, match="clears GameMode preload"):
        resolve(
            host,
            validate_installation(proton_tree),
            Backend.UMU,
            GraphicsSettings((("gamemode", "on"),)),
            set(),
        )


def test_gamescope_session_type_alone_leaves_endpoint_unknown(
    graphics_host: Host,
    proton_tree: Path,
) -> None:
    host = replace(graphics_host, display=display({"XDG_SESSION_TYPE": "x11"}))
    with pytest.raises(ValueError, match=r"display endpoint is unverified \(unknown\)"):
        resolve(
            host,
            validate_installation(proton_tree),
            Backend.DIRECT,
            GraphicsSettings((("gamescope", "on"),)),
            set(),
        )


@pytest.mark.parametrize("option", ["hdr", "gamescope", "dxvk_hud"])
def test_software_vulkan_cannot_confirm_graphics_capabilities(
    graphics_host: Host,
    ge_proton_11_17: Path,
    option: str,
) -> None:
    add_contracts(ge_proton_11_17)
    software = parse_summary(
        SUMMARY.replace("DISCRETE_GPU", "CPU").replace("MESA_RADV", "MESA_LLVMPIPE")
    )
    host = replace(graphics_host, vulkan=software)
    values = {"hdr": "experimental", "gamescope": "on", "dxvk_hud": "full"}
    options: tuple[tuple[str, str], ...] = (("wayland", "on"),) if option == "hdr" else ()
    options += ((option, values[option]),)
    with pytest.raises(ValueError, match=r"\(unavailable\)"):
        resolve(
            host,
            validate_installation(ge_proton_11_17),
            Backend.UMU,
            GraphicsSettings(options),
            set(),
        )


def test_arch_mangohud_layers_are_host_evidence_only(
    graphics_host: Host, proton_tree: Path
) -> None:
    layers = ("VK_LAYER_MANGOHUD_overlay_x86", "VK_LAYER_MANGOHUD_overlay_x86_64")
    host = replace(graphics_host, vulkan=replace(graphics_host.vulkan, layers=layers))
    installation = validate_installation(proton_tree)
    capability = report(host, installation, Backend.UMU)["mangohud"]
    assert capability.state == State.SUPPORTED
    assert "container visibility unverified" in capability.reason
    settings = GraphicsSettings((("mangohud", "on"),))
    result = resolve(host, installation, Backend.UMU, settings, set())
    assert result.environment.entries == (("MANGOHUD", "1"),)
    wrong = replace(host, vulkan=replace(host.vulkan, layers=("VK_LAYER_MANGOHUD_overlay_fake",)))
    assert report(wrong, installation, Backend.UMU)["mangohud"].state == State.UNKNOWN


def test_ge_series_requires_a_verified_handler(ge_proton_11_17: Path) -> None:
    (ge_proton_11_17 / "version").write_text("1760000000 GE-Proton11-19\n")
    script = ge_proton_11_17 / "proton"
    script.write_text(
        script.read_text() + '# self.check_environment("PROTON_ENABLE_WAYLAND", "wayland")\n'
    )
    decisions = contracts(validate_installation(ge_proton_11_17))
    assert decisions["wayland"].state == State.UNKNOWN
    assert decisions["hdr"].state == State.UNSUPPORTED
    assert decisions["dxvk_hud"].state == State.UNKNOWN
    add_contracts(ge_proton_11_17)
    decisions = contracts(validate_installation(ge_proton_11_17))
    assert decisions["wayland"].state == State.SUPPORTED
    assert decisions["dxvk_hud"].state == State.SUPPORTED


def test_pipeline_library_requires_device_extension(
    graphics_host: Host, ge_proton_11_17: Path
) -> None:
    add_contracts(ge_proton_11_17)
    installation = validate_installation(ge_proton_11_17)
    settings = GraphicsSettings((("dxvk_gpl", "on"),))
    for extensions, state in ((None, "unknown"), ((), "unsupported")):
        device = replace(graphics_host.vulkan.devices[0], extensions=extensions)
        host = replace(graphics_host, vulkan=replace(graphics_host.vulkan, devices=(device,)))
        with pytest.raises(ValueError, match=state):
            resolve(host, installation, Backend.DIRECT, settings, set())
    supported = replace(
        graphics_host.vulkan.devices[0], extensions=("VK_EXT_graphics_pipeline_library",)
    )
    host = replace(graphics_host, vulkan=replace(graphics_host.vulkan, devices=(supported,)))
    result = resolve(host, installation, Backend.DIRECT, settings, set())
    assert result.environment.entries == (
        ("DXVK_CONFIG", "dxvk.enableGraphicsPipelineLibrary=True"),
    )


def test_advanced_gamescope_requires_help_evidence(graphics_host: Host, proton_tree: Path) -> None:
    settings = GraphicsSettings((("gamescope", "on"), ("gamescope_window", "fullscreen")))
    with pytest.raises(ValueError, match="Gamescope --help did not provide option evidence"):
        resolve(graphics_host, validate_installation(proton_tree), Backend.UMU, settings, set())
