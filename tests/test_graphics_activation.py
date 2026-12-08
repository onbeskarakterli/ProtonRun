import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from protonrun.cli.graphics import observe_for_launch
from protonrun.core.executables import Executable
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.settings import (
    ApplicationSettings,
    Backend,
    LaunchOptions,
    LaunchRequest,
    LaunchSettings,
    Profile,
)
from protonrun.graphics.activation import active_options
from protonrun.graphics.components import Components
from protonrun.graphics.display import Display
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.resolver import Host, resolve
from protonrun.graphics.vulkan import parse_summary
from protonrun.proton.discovery import validate_installation

ROOT = Path(__file__).resolve().parents[1]
DISCRETE = "0000:03:00.0"
INTEGRATED = "0000:18:00.0"


@pytest.fixture
def host() -> Host:
    ready = Capability(State.SUPPORTED, "Wayland fixture")
    unknown = Capability(State.UNKNOWN, "unverified")
    vulkan = parse_summary(
        "Vulkan Instance Version: 1.4.363\n"
        "VK_LAYER_MANGOHUD_overlay_x86_64 (MangoHud)\n"
        "GPU0:\n"
        "  vendorID = 0x1002\n  deviceID = 0x744c\n"
        "  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU\n  driverID = DRIVER_ID_MESA_RADV\n"
    )
    gpus = (
        Gpu(DISCRETE, "0x1002", "0x744c", "AMD", "amdgpu", ("/dev/dri/renderD128",), "RDNA 3"),
        Gpu(INTEGRATED, "0x1002", "0x164e", "AMD", "amdgpu", ("/dev/dri/renderD129",), "RDNA 2"),
    )
    return Host(
        gpus,
        vulkan,
        Display("wayland", ready, unknown, unknown),
        Components(
            mangohud="/tools/mangohud",
            gamescope="/tools/gamescope",
            mangohud_version="0.8.4",
            gamescope_options={"--nested-width": (), "--nested-height": ()},
        ),
        monitoring_slots=(DISCRETE, INTEGRATED),
    )


@pytest.fixture
def graphics_proton(ge_proton_11_17: Path) -> Path:
    script = ge_proton_11_17 / "proton"
    script.write_text(
        script.read_text()
        + "def graphics_contracts(self):\n"
        + '    self.check_environment("PROTON_USE_WINED3D", "wined3d")\n'
    )
    return ge_proton_11_17


def values(host: Host, root: Path, **options: str) -> dict[str, str]:
    result = resolve(
        host,
        validate_installation(root),
        Backend.DIRECT,
        GraphicsSettings(tuple(options.items())),
        set(),
    )
    return dict(result.environment.entries)


def test_default_shortcuts_never_generate_overrides(host: Host, graphics_proton: Path) -> None:
    result = values(
        host,
        graphics_proton,
        mangohud="on",
        mangohud_preset="basic",
        mangohud_toggle="auto",
        mangohud_toggle_preset="auto",
        mangohud_toggle_position="auto",
    )
    assert "toggle_" not in result["MANGOHUD_CONFIG"]
    assert values(host, graphics_proton, mangohud="on") == {"MANGOHUD": "1"}


def test_custom_shortcuts_can_reset_independently(host: Host, graphics_proton: Path) -> None:
    options = dict(
        mangohud="on",
        mangohud_toggle="Control_R+F12",
        mangohud_toggle_preset="Alt_R+F10",
        mangohud_toggle_position="Control_R+F11",
    )
    original = values(host, graphics_proton, **options)["MANGOHUD_CONFIG"]
    assert "toggle_hud=Control_R+F12" in original
    assert "toggle_preset=Alt_R+F10" in original
    assert "toggle_hud_position=Control_R+F11" in original
    options["mangohud_toggle_preset"] = "auto"
    updated = values(host, graphics_proton, **options)["MANGOHUD_CONFIG"]
    assert "toggle_preset=" not in updated
    assert "toggle_hud=Control_R+F12" in updated
    assert "toggle_hud_position=Control_R+F11" in updated


@pytest.mark.parametrize(
    "options",
    [
        {"mangohud_toggle": "Shift_R+F10"},
        {"mangohud_toggle_position": "Shift_R+F12"},
        {"mangohud_toggle_preset": "Shift_R+F9"},
        {"mangohud_toggle_preset": "Alt_R+F1", "mangohud_toggle_position": "Alt_R+F1"},
    ],
)
def test_shortcuts_reject_custom_and_upstream_collisions(
    host: Host,
    graphics_proton: Path,
    options: dict[str, str],
) -> None:
    with pytest.raises(ValueError, match="MangoHud shortcut .* conflicts"):
        values(host, graphics_proton, mangohud="on", **options)


@pytest.mark.parametrize(
    ("mode", "pci"),
    [
        ("auto", None),
        ("all", None),
        ("follow", DISCRETE),
        ("specific", INTEGRATED),
    ],
)
def test_monitoring_does_not_change_rendering_gpu(
    host: Host,
    graphics_proton: Path,
    mode: str,
    pci: str | None,
) -> None:
    result = values(
        host,
        graphics_proton,
        gpu=DISCRETE,
        mangohud="on",
        mangohud_gpu_mode=mode,
        mangohud_gpu=INTEGRATED,
        mangohud_gpu_name="on",
    )
    assert result["DRI_PRIME"] == "pci-0000_03_00_0!"
    config = result["MANGOHUD_CONFIG"]
    assert f"gpu_name={int(pci is None)}" in config and "gpu_list" not in config
    fields = config.split(",")
    expected = "pci_dev=" + pci.replace(":", r"\:") if pci else None
    assert [field for field in fields if field.startswith("pci_dev=")] == (
        [expected] if expected else []
    )


def test_monitoring_without_a_rendering_override(host: Host, graphics_proton: Path) -> None:
    result = values(
        host, graphics_proton, mangohud="on", mangohud_gpu_mode="specific", mangohud_gpu=INTEGRATED
    )
    assert r"pci_dev=0000\:18\:00.0" in result["MANGOHUD_CONFIG"]
    assert "DRI_PRIME" not in result
    with pytest.raises(ValueError, match="requires an explicit gpu PCI address"):
        values(host, graphics_proton, mangohud="on", mangohud_gpu_mode="follow")


def test_monitoring_rejects_missing_or_ambiguous_pci(host: Host, graphics_proton: Path) -> None:
    for slots, reason in (((), "absent"), ((INTEGRATED, INTEGRATED), "ambiguous")):
        with pytest.raises(ValueError, match=reason):
            values(
                replace(host, monitoring_slots=slots),
                graphics_proton,
                mangohud="on",
                mangohud_gpu_mode="specific",
                mangohud_gpu=INTEGRATED,
            )


def test_parent_off_skips_inactive_children_and_conflicts(
    host: Host, graphics_proton: Path
) -> None:
    settings = GraphicsSettings(
        (
            ("mangohud", "off"),
            ("mangohud_fps", "30"),
            ("mangohud_toggle", "Shift_R+F10"),
            ("mangohud_gpu_mode", "specific"),
            ("gamescope", "off"),
            ("gamescope_fps", "50"),
            ("gamescope_internal", "1280x720"),
            ("dxvk_hud", "off"),
            ("dxvk_hud_items", "latency"),
            ("dxvk_hud_scale", "1.5"),
            ("allow_dual_hud", "on"),
            ("dxvk_fps", "60"),
        )
    )
    result = resolve(
        replace(host, components=Components()),
        validate_installation(graphics_proton),
        Backend.UMU,
        settings,
        {"MANGOHUD_CONFIGFILE"},
    )
    assert dict(result.environment.entries) == {
        "MANGOHUD": "0",
        "DXVK_HUD": "0",
        "DXVK_CONFIG": "dxgi.maxFrameRate=60;d3d9.maxFrameRate=60",
    }
    assert not result.wrappers


def test_retained_settings_restore_across_layers(
    host: Host, graphics_proton: Path, tmp_path: Path
) -> None:
    saved = GraphicsSettings(
        (
            ("mangohud", "on"),
            ("mangohud_preset", "custom"),
            ("mangohud_items", "fps,gpu_stats"),
            ("mangohud_fps", "60"),
            ("mangohud_toggle", "Control_R+F12"),
        )
    )
    executable = Executable.identify(tmp_path / "test.exe")
    app = ApplicationSettings(LaunchSettings(graphics=saved))
    profile = Profile(executable, LaunchOptions(graphics=GraphicsSettings((("mangohud", "off"),))))
    disabled = LaunchRequest(executable).effective(app, profile)
    assert dict(disabled.graphics.entries)["mangohud_items"] == "fps,gpu_stats"
    assert active_options(disabled.graphics) == {"mangohud": "off"}
    enabled = LaunchRequest(
        executable, LaunchOptions(graphics=GraphicsSettings((("mangohud", "on"),)))
    )
    result = resolve(
        host,
        validate_installation(graphics_proton),
        Backend.UMU,
        enabled.effective(app, profile).graphics,
        set(),
    )
    config = dict(result.environment.entries)["MANGOHUD_CONFIG"]
    assert "fps_limit=60" in config and "toggle_hud=Control_R+F12" in config


def test_preset_switch_deactivates_and_restores_custom_metrics(
    host: Host, graphics_proton: Path
) -> None:
    dxvk = {"dxvk_hud_items": "frametimes,gpuload"}
    assert values(host, graphics_proton, dxvk_hud="fps", **dxvk)["DXVK_HUD"] == "fps"
    assert (
        values(host, graphics_proton, dxvk_hud="custom", **dxvk)["DXVK_HUD"] == "frametimes,gpuload"
    )
    mango = {"mangohud": "on", "mangohud_items": "vram"}
    preset = values(host, graphics_proton, mangohud_preset="fps", **mango)["MANGOHUD_CONFIG"]
    custom = values(host, graphics_proton, mangohud_preset="custom", **mango)["MANGOHUD_CONFIG"]
    assert "vram=" not in preset and "vram=1" in custom


def test_inactive_children_skip_component_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "protonrun.cli.graphics.observe", lambda **_: pytest.fail("unexpected probe")
    )
    options = GraphicsSettings((("mangohud_fps", "60"), ("gamescope_fps", "30")))
    assert observe_for_launch(LaunchSettings(graphics=options), report_host=False) is None


def test_source_plan_reports_inactive_options_without_preparing_prefix(
    graphics_proton: Path,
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
        "PRIVATE_TOKEN": "private-value",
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
        str(graphics_proton),
        "--graphics",
        "mangohud_fps=60",
        "--graphics",
        "gamescope=off",
        "--graphics",
        "gamescope_internal=1280x720",
        str(game),
    ]
    text = subprocess.check_output(command, cwd=ROOT, env=env, text=True, timeout=15)
    result = json.loads(text)
    assert result["inactive_graphics_options"] == ["gamescope_internal", "mangohud_fps"]
    assert result["graphics"]["mangohud_fps"] == "60"
    assert not result["graphics_environment_names"] and not result["wrappers"]
    assert "private-value" not in text and not (tmp_path / "state").exists()
    assert not Path(result["compatibility_root"]).exists()


def test_monitoring_requires_a_complete_drm_inventory(host: Host, graphics_proton: Path) -> None:
    unavailable = replace(host, monitoring_slots=None)
    with pytest.raises(ValueError, match="could not be read completely"):
        values(
            unavailable,
            graphics_proton,
            mangohud="on",
            mangohud_gpu_mode="specific",
            mangohud_gpu=INTEGRATED,
        )


def test_launch_discovery_probes_only_active_tools(
    host: Host,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def observe(_environment: object, **kwargs: object) -> Host:
        assert kwargs["enabled_tools"] == frozenset({"mangohud"})
        assert kwargs["versions"] == frozenset({"mangohud"})
        return host

    monkeypatch.setattr("protonrun.cli.graphics.observe", observe)
    graphics = GraphicsSettings(
        (
            ("mangohud", "on"),
            ("mangohud_font_size", "20"),
            ("gamescope", "off"),
            ("gamescope_internal", "1280x720"),
        )
    )
    assert observe_for_launch(LaunchSettings(graphics=graphics), report_host=False) is host


def test_reenabling_gamescope_restores_saved_wrapper_settings(
    host: Host, graphics_proton: Path
) -> None:
    installation = validate_installation(graphics_proton)
    saved = GraphicsSettings((("gamescope", "off"), ("gamescope_internal", "1280x720")))
    assert not resolve(host, installation, Backend.UMU, saved, set()).wrappers
    active = saved.override(GraphicsSettings((("gamescope", "on"),)))
    assert resolve(host, installation, Backend.UMU, active, set()).wrappers == (
        "/tools/gamescope",
        "--nested-width",
        "1280",
        "--nested-height",
        "720",
        "--",
    )
