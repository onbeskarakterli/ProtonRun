from dataclasses import replace
from pathlib import Path

import pytest

from protonrun.cli.graphics import launch_probes, wrap
from protonrun.core.executables import Executable
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, LaunchSettings
from protonrun.graphics.catalog import catalog
from protonrun.graphics.components import Components, components
from protonrun.graphics.display import Display
from protonrun.graphics.resolver import Host, resolve
from protonrun.graphics.vulkan import parse_summary
from protonrun.launch import direct, umu
from protonrun.proton.discovery import validate_installation


@pytest.fixture
def host(tmp_path: Path) -> Host:
    launcher = tmp_path / "gamescope"
    launcher.write_text(
        "#!/bin/sh\nprintf '%s\\n' '  --mangoapp   overlay' '  --force-grab-cursor   capture'\n"
    )
    launcher.chmod(0o700)
    for name in ("umu-run", "mangoapp"):
        (tmp_path / name).touch(mode=0o700)
    (tmp_path / "steam.sh").touch()
    vulkan = parse_summary(
        "Vulkan Instance Version: 1.4.363\nGPU0:\n"
        "  vendorID = 0x1002\n  deviceID = 0x744c\n"
        "  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU\n  driverID = DRIVER_ID_MESA_RADV\n"
    )
    ready = Capability(State.SUPPORTED, "fixture display")
    observed = components(str(tmp_path), versions=frozenset({"gamescope"}))
    return Host((), vulkan, Display("wayland", ready, ready, ready), observed)


@pytest.mark.parametrize("backend", list(Backend))
def test_mangoapp_wraps_both_backends_and_translates_profile(
    host: Host, tmp_path: Path, proton_tree: Path, backend: Backend
) -> None:
    options = {
        "gamescope": "on",
        "mangohud": "on",
        "mangohud_preset": "custom",
        "mangohud_items": "fps,frametime,gpu_stats,cpu_stats,frame_timing",
        "mangohud_order": "cpu_stats,fps",
        "mangoapp_resolution": "off",
        "gamescope_cursor_grab": "on",
    }
    settings = LaunchSettings(backend=backend, graphics=GraphicsSettings(tuple(options.items())))
    install = validate_installation(proton_tree)
    plan = resolve(host, install, backend, settings.graphics, set())
    root = tmp_path / "compat"
    paths = PrefixPaths(root, root / "pfx")
    exe = Executable.identify(tmp_path / "game.exe")
    environment = {"PATH": f"{tmp_path}:/usr/bin:/bin"}
    command = (
        umu.plan(exe, settings, install, paths, environment, graphics=plan.environment)
        if backend == Backend.UMU
        else direct.plan(
            exe, settings, install, paths, environment, tmp_path, graphics=plan.environment
        )
    )
    wrapped = wrap(command, plan)
    assert wrapped.arguments == (
        str(tmp_path / "gamescope"),
        "--force-grab-cursor",
        "--mangoapp",
        "--",
        *command.arguments,
    )
    assert wrapped.environment["MANGOHUD"] == "0"
    tokens = wrapped.environment["MANGOHUD_CONFIG"].split(",")
    assert tokens.index("cpu_stats=1") < tokens.index("fps=1") < tokens.index("gpu_stats=1")
    assert {"fsr=1", "resolution=0", "frametime=1", "frame_timing=1"} <= set(tokens)
    assert plan.monitoring is None


@pytest.mark.parametrize(
    ("updates", "occupied", "error"),
    [
        ({"dxvk_hud": "fps", "allow_dual_hud": "on"}, set(), "conflicts with the DXVK HUD"),
        ({}, {"MANGOHUD_CONFIG"}, "external MANGOHUD_CONFIG"),
        ({}, {"DXVK_HUD"}, "external DXVK_HUD"),
        ({"mangohud_fps": "60"}, set(), "use gamescope_fps"),
        ({"mangohud_gpu_mode": "follow"}, set(), "Follow or Specific"),
        ({"mangohud_gpu_mode": "specific"}, set(), "Follow or Specific"),
        ({"mangohud_gpu_name": "on"}, set(), "game's GPU name"),
    ],
)
def test_mangoapp_reports_conflicts(
    host: Host, proton_tree: Path, updates: dict[str, str], occupied: set[str], error: str
) -> None:
    options = {"gamescope": "on", "mangohud": "on"} | updates
    with pytest.raises(ValueError, match=error):
        resolve(
            host,
            validate_installation(proton_tree),
            Backend.UMU,
            GraphicsSettings(tuple(options.items())),
            occupied,
        )


@pytest.mark.parametrize(
    ("app", "flags", "error"),
    [
        (None, {"--mangoapp": ()}, "executable missing"),
        ("/tools/mangoapp", None, "did not provide MangoApp evidence"),
        ("/tools/mangoapp", {"--help": ()}, "omits --mangoapp"),
    ],
)
def test_mangoapp_requires_executable_and_advertised_switch(
    host: Host,
    proton_tree: Path,
    app: str | None,
    flags: dict[str, tuple[str, ...]] | None,
    error: str,
) -> None:
    observed = replace(
        host, components=replace(host.components, mangoapp=app, gamescope_options=flags)
    )
    graphics = GraphicsSettings((("gamescope", "on"), ("mangohud", "on")))
    with pytest.raises(ValueError, match=error):
        resolve(observed, validate_installation(proton_tree), Backend.UMU, graphics, set())


def test_regular_overlay_and_cursor_only_keep_existing_paths(host: Host, proton_tree: Path) -> None:
    install = validate_installation(proton_tree)
    with_layer = replace(
        host,
        components=Components(mangohud="/tools/mangohud"),
        vulkan=replace(host.vulkan, layers=("VK_LAYER_MANGOHUD_overlay_x86_64",)),
    )
    standard = GraphicsSettings((("mangohud", "on"), ("mangoapp_fsr", "off")))
    result = resolve(with_layer, install, Backend.UMU, standard, set())
    assert result.environment.entries == (("MANGOHUD", "1"),)
    assert not result.wrappers
    cursor = GraphicsSettings((("gamescope", "on"), ("gamescope_cursor_grab", "on")))
    assert resolve(host, install, Backend.UMU, cursor, set()).wrappers[1:] == (
        "--force-grab-cursor",
        "--",
    )
    assert launch_probes(
        {"gamescope": "on", "mangohud": "on"}, frozenset({"gamescope"}), False
    ) == {"gamescope"}
    assert catalog()["mangoapp_fsr"]["active_when"] == {
        "gamescope": ("on",),
        "mangohud": ("on",),
    }
