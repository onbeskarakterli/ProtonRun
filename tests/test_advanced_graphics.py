import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from protonrun.cli.graphics import wrap
from protonrun.core.executables import Executable
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import (
    ApplicationSettings,
    Backend,
    LaunchOptions,
    LaunchRequest,
    LaunchSettings,
    Profile,
)
from protonrun.graphics.components import Components
from protonrun.graphics.display import Display
from protonrun.graphics.resolver import Host, resolve
from protonrun.graphics.vulkan import parse_summary
from protonrun.launch import direct, umu
from protonrun.proton.discovery import validate_installation
from protonrun.storage.configuration import Configuration
from protonrun.storage.profiles import Profiles

ROOT = Path(__file__).resolve().parents[1]
VULKAN = """Vulkan Instance Version: 1.4.363
VK_LAYER_MANGOHUD_overlay_x86_64 (MangoHud)
GPU0:
  vendorID = 0x1002
  deviceID = 0x744c
  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
  driverID = DRIVER_ID_MESA_RADV
"""


@pytest.fixture
def graphics_host() -> Host:
    ready = Capability(State.SUPPORTED, "observed fixture socket")
    unknown = Capability(State.UNKNOWN, "unverified")
    return Host(
        (),
        parse_summary(VULKAN),
        Display("wayland", ready, unknown, unknown),
        Components(
            "/tools/mangohud",
            "/tools/gamemoderun",
            "/tools/gamescope",
            "0.8.4",
            "1.8.2",
            "3.17.1",
            {
                **dict.fromkeys(
                    (
                        "--nested-width --nested-height --output-width --output-height --nested-refresh "
                        "--framerate-limit --borderless --hide-cursor-delay --force-grab-cursor"
                    ).split(),
                    (),
                ),
                "--scaler": ("integer", "fit"),
                "--filter": ("fsr", "nis"),
            },
        ),
    )


@pytest.fixture
def advanced_proton(ge_proton_11_17: Path) -> Path:
    script = ge_proton_11_17 / "proton"
    script.write_text(
        script.read_text()
        + "def graphics_contracts(self):\n"
        + '    self.check_environment("PROTON_USE_WINED3D", "wined3d")\n'
        + '    self.check_environment("PROTON_DISABLE_NVAPI", "disablenvapi")\n'
    )
    return ge_proton_11_17


def planned(
    graphics_host: Host,
    proton: Path,
    *,
    occupied: set[str] | None = None,
    **options: str,
) -> dict[str, str]:
    graphics = GraphicsSettings(tuple(options.items()))
    return dict(
        resolve(
            graphics_host,
            validate_installation(proton),
            Backend.UMU,
            graphics,
            occupied or set(),
        ).environment.entries
    )


@pytest.mark.parametrize(
    ("preset", "expected"),
    [
        ("off", "0"),
        ("fps", "fps"),
        ("basic", "fps,devinfo,gpuload"),
        ("performance", "fps,frametimes,gpuload,memory"),
        ("full", "full"),
    ],
)
def test_dxvk_hud_presets(
    graphics_host: Host, advanced_proton: Path, preset: str, expected: str
) -> None:
    assert planned(graphics_host, advanced_proton, dxvk_hud=preset)["DXVK_HUD"] == expected
    assert "DXVK_HUD" not in planned(graphics_host, advanced_proton)


def test_dxvk_custom_style_and_companion_configuration(
    graphics_host: Host, advanced_proton: Path
) -> None:
    values = planned(
        graphics_host,
        advanced_proton,
        dxvk_hud="custom",
        dxvk_hud_items="fps,latency,allocations",
        dxvk_hud_scale="1.25",
        dxvk_hud_opacity="0.5",
        dxvk_fps="60",
        dxvk_gpl="off",
        dxvk_log="debug",
        vkd3d_log="warn",
        nvapi="off",
    )
    assert values == {
        "DXVK_HUD": "fps,latency,allocations,scale=1.25,opacity=0.5",
        "DXVK_CONFIG": "dxgi.maxFrameRate=60;d3d9.maxFrameRate=60;dxvk.enableGraphicsPipelineLibrary=False",
        "DXVK_LOG_LEVEL": "debug",
        "DXVK_LOG_PATH": "none",
        "VKD3D_DEBUG": "warn",
        "PROTON_DISABLE_NVAPI": "1",
    }


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("dxvk_hud_items", "fps,fps"),
        ("dxvk_hud_items", "samplers"),
        ("dxvk_hud_scale", "0.20"),
        ("dxvk_hud_scale", "NaN"),
        ("dxvk_hud_opacity", "1.1"),
        ("mangohud_fps", "-1"),
        ("mangohud_toggle", "F12,read_cfg=1"),
        ("gamescope_internal", "640x0"),
        ("gamescope_cursor_delay", "99999"),
    ],
)
def test_option_validation_rejects_malformed_values(key: str, value: str) -> None:
    with pytest.raises(ValueError, match=key):
        GraphicsSettings(((key, value),))


def test_mango_process_configuration_is_deterministic(
    graphics_host: Host,
    advanced_proton: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = tmp_path / "MangoHud" / "MangoHud.conf"
    config.parent.mkdir()
    config.write_text("fps_limit=72\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    result = planned(
        graphics_host,
        advanced_proton,
        mangohud="on",
        mangohud_preset="custom",
        mangohud_items="fps,gpu_temp,vram",
        mangohud_position="bottom-right",
        mangohud_font_size="20",
        mangohud_opacity="0.8",
        mangohud_toggle="Control_R+F10",
        mangohud_fps="60",
    )
    assert result["MANGOHUD"] == "1"
    values = dict(item.split("=") for item in result["MANGOHUD_CONFIG"].split(","))
    assert values["legacy_layout"] == "0"
    assert values["fps"] == values["gpu_temp"] == values["vram"] == "1"
    assert values["frame_timing"] == values["cpu_stats"] == "0"
    assert values["toggle_hud"] == "Control_R+F10" and values["fps_limit"] == "60"
    assert values["position"] == "bottom-right" and values["alpha"] == "0.8"
    assert config.read_text() == "fps_limit=72\n"
    assert "read_cfg" not in values


@pytest.mark.parametrize(
    ("options", "occupied", "reason"),
    [
        ({"dxvk_hud": "custom"}, set(), "requires dxvk_hud_items"),
        ({"mangohud": "on", "dxvk_hud": "basic"}, set(), "allow_dual_hud"),
        ({"mangohud": "on", "mangohud_preset": "fps"}, {"MANGOHUD_CONFIGFILE"}, "conflicts"),
        ({"dxvk_fps": "60", "mangohud": "on", "mangohud_fps": "72"}, set(), "only one typed"),
        ({"dxvk_fps": "60", "dxvk_gpl": "off"}, {"DXVK_CONFIG"}, "conflicts"),
        ({"vkd3d_log": "warn"}, {"VKD3D_LOG_FILE"}, "conflicts"),
        ({"dxvk_gpl": "on"}, set(), "extension is unverified"),
        (
            {"gamescope": "on", "gamescope_scaler": "integer", "gamescope_filter": "nis"},
            set(),
            "integer scaling",
        ),
    ],
)
def test_advanced_configuration_conflicts(
    graphics_host: Host,
    advanced_proton: Path,
    options: dict[str, str],
    occupied: set[str],
    reason: str,
) -> None:
    with pytest.raises(ValueError, match=reason):
        planned(graphics_host, advanced_proton, occupied=occupied, **options)


def test_both_overlays_require_explicit_permission(
    graphics_host: Host, advanced_proton: Path
) -> None:
    values = planned(
        graphics_host,
        advanced_proton,
        mangohud="on",
        dxvk_hud="fps",
        allow_dual_hud="on",
    )
    assert values == {"MANGOHUD": "1", "DXVK_HUD": "fps"}


SCOPE_SETTINGS = GraphicsSettings(
    (
        ("gamescope", "on"),
        ("gamescope_internal", "1280x720"),
        ("gamescope_output", "1920x1080"),
        ("gamescope_refresh", "120"),
        ("gamescope_fps", "60"),
        ("gamescope_window", "borderless"),
        ("gamescope_scaler", "fit"),
        ("gamescope_filter", "fsr"),
        ("gamescope_cursor_delay", "1500"),
        ("gamescope_cursor_grab", "on"),
    )
)


@pytest.mark.parametrize("backend", list(Backend))
def test_advanced_gamescope_arguments_precede_backend(
    graphics_host: Host,
    advanced_proton: Path,
    tmp_path: Path,
    backend: Backend,
) -> None:
    launcher = tmp_path / "umu-run"
    launcher.touch(mode=0o700)
    (tmp_path / "steam.sh").touch()
    install = validate_installation(advanced_proton)
    executable = Executable.identify(tmp_path / "game client.exe")
    paths = PrefixPaths(tmp_path / "prefix", tmp_path / "prefix/pfx")
    settings = LaunchSettings(backend=backend, arguments=("a b", ";"))
    host = {"PATH": str(tmp_path) + os.pathsep + os.defpath}
    contribution = resolve(graphics_host, install, backend, SCOPE_SETTINGS, set())
    executable_args: tuple[str, ...]
    if backend == Backend.UMU:
        command = umu.plan(executable, settings, install, paths, host)
        executable_args = (str(launcher),)
    else:
        command = direct.plan(executable, settings, install, paths, host, tmp_path)
        executable_args = (str(install.executable), "waitforexitandrun")
    assert wrap(command, contribution).arguments == (
        "/tools/gamescope",
        "--nested-width",
        "1280",
        "--nested-height",
        "720",
        "--output-width",
        "1920",
        "--output-height",
        "1080",
        "--nested-refresh",
        "120",
        "--framerate-limit",
        "60",
        "--scaler",
        "fit",
        "--filter",
        "fsr",
        "--hide-cursor-delay",
        "1500",
        "--borderless",
        "--force-grab-cursor",
        "--",
        *executable_args,
        str(executable.path),
        "a b",
        ";",
    )


def test_settings_round_trip_and_per_key_reset(tmp_path: Path) -> None:
    config = Configuration(tmp_path / "settings.json")
    config.store.path.write_text(
        '{"schema_version":1,"data":{"defaults":{"graphics":{"dxvk_hud":"fps"}}}}'
    )
    old = config.load()
    assert dict(old.defaults.graphics.entries) == {"dxvk_hud": "fps"}
    config.save(
        ApplicationSettings(
            LaunchSettings(
                graphics=GraphicsSettings(
                    (
                        ("dxvk_hud", "basic"),
                        ("dxvk_hud_scale", "1.5"),
                    )
                )
            )
        )
    )
    exe = Executable.identify(tmp_path / "game.exe")
    profiles = Profiles(tmp_path / "profiles.json")
    profiles.save(
        Profile(exe, LaunchOptions(graphics=GraphicsSettings((("dxvk_hud", "performance"),))))
    )
    request = LaunchRequest(
        exe, LaunchOptions(graphics=GraphicsSettings((("dxvk_hud_scale", "auto"),)))
    )
    result = request.effective(config.load(), profiles.load(exe))
    assert dict(result.graphics.entries) == {"dxvk_hud": "performance", "dxvk_hud_scale": "auto"}
    assert json.loads(config.store.path.read_text())["schema_version"] == 2


def test_catalog_is_available_from_source_without_site_packages() -> None:
    command = [sys.executable, "-S", "-m", "protonrun.cli", "graphics-options"]
    metadata = json.loads(
        subprocess.check_output(
            command,
            cwd=ROOT,
            env={"PYTHONPATH": str(ROOT / "src")},
            text=True,
            timeout=15,
        )
    )
    assert metadata["dxvk_hud"]["default"] == "off"
    assert metadata["mangohud_items"]["control"] == "multi"
    assert metadata["gamescope_internal"]["reset"] == "auto"
    requirements = metadata["mangohud_gpu_mode"]["backend_requirements"]
    assert requirements["direct"] == "Live host DRM inventory"
    assert "--umu-drm-log" in requirements["umu"]
    assert "automatic identity resolution remains open" in requirements["umu"]


def test_advanced_source_plan_is_read_only_and_redacts_values(
    advanced_proton: Path,
    tmp_path: Path,
) -> None:
    game = tmp_path / "test.exe"
    game.touch()
    launcher = tmp_path / "umu-run"
    launcher.write_text("#!/bin/sh\nexit 23\n")
    launcher.chmod(0o700)
    env = {
        "HOME": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "PYTHONPATH": str(ROOT / "src"),
        "PATH": str(tmp_path),
        "PRIVATE_API_TOKEN": "private-value",
    }
    command = [
        sys.executable,
        "-S",
        "-m",
        "protonrun.cli",
        "launch",
        "--isolated",
        "--plan",
        "--proton",
        str(advanced_proton),
        "--graphics",
        "dxvk_hud=off",
        str(game),
        "--",
        "private-argument",
    ]
    text = subprocess.check_output(command, cwd=ROOT, env=env, text=True, timeout=15)
    result = json.loads(text)
    assert result["graphics"]["dxvk_hud"] == "off"
    assert result["graphics_environment_names"] == ["DXVK_HUD"]
    assert "private-value" not in text and "private-argument" not in text
    assert not (tmp_path / "state").exists()
    assert not Path(result["compatibility_root"]).exists()
