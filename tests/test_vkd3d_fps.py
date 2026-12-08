import os
from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, LaunchSettings
from protonrun.graphics.catalog import catalog
from protonrun.graphics.components import Components
from protonrun.graphics.display import Display
from protonrun.graphics.resolver import Host, resolve
from protonrun.graphics.vulkan import parse_summary
from protonrun.launch import direct, umu
from protonrun.proton.discovery import validate_installation


@pytest.fixture
def host() -> Host:
    vulkan = parse_summary(
        "Vulkan Instance Version: 1.4.363\n"
        "VK_LAYER_MANGOHUD_overlay_x86_64 (MangoHud)\nGPU0:\n"
        "  vendorID = 0x1002\n  deviceID = 0x744c\n"
        "  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU\n  driverID = DRIVER_ID_MESA_RADV\n"
    )
    ready = Capability(State.SUPPORTED, "fixture display")
    tools = Components(
        mangohud="/tools/mangohud",
        gamescope="/tools/gamescope",
        mangoapp="/tools/mangoapp",
        gamescope_options={"--mangoapp": ()},
    )
    return Host((), vulkan, Display("wayland", ready, ready, ready), tools)


@pytest.fixture
def reviewed_proton(proton_tree: Path) -> Path:
    proton = proton_tree / "proton"
    proton.write_text(
        proton.read_text() + '    self.check_environment("PROTON_USE_WINED3D", "wined3d")\n'
    )
    return proton_tree


@pytest.mark.parametrize("backend", list(Backend))
@pytest.mark.parametrize("version", ["GE-Proton11-17", "Proton 10.0"])
@pytest.mark.parametrize("fps", ["auto", "0", "120", "1000"])
def test_frame_rate_reaches_either_backend(
    backend: Backend, version: str, fps: str, host: Host, reviewed_proton: Path, tmp_path: Path
) -> None:
    if version == "Proton 10.0":
        (reviewed_proton / "version").write_text("1760000000 Proton 10.0\n")
    installation = validate_installation(reviewed_proton)
    graphics = GraphicsSettings((("vkd3d_fps", fps),))
    settings = LaunchSettings(backend=backend, graphics=graphics)
    plan = resolve(host, installation, backend, graphics, set())
    root = tmp_path / "compat"
    paths = PrefixPaths(root, root / "pfx")
    exe = Executable.identify(tmp_path / "game.exe")
    (tmp_path / "steam.sh").touch()
    (tmp_path / "umu-run").touch(mode=0o700)
    env = {"PATH": f"{tmp_path}{os.pathsep}{os.defpath}"}
    command = (
        direct.plan(exe, settings, installation, paths, env, tmp_path, graphics=plan.environment)
        if backend == Backend.DIRECT
        else umu.plan(exe, settings, installation, paths, env, graphics=plan.environment)
    )
    assert command.environment.get("VKD3D_FRAME_RATE") == (None if fps == "auto" else fps)


@pytest.mark.parametrize(
    "extra", [{}, {"mangohud": "on"}, {"gamescope": "on"}, {"gamescope": "on", "mangohud": "on"}]
)
def test_limiter_can_run_with_optional_wrappers(
    host: Host, reviewed_proton: Path, extra: dict[str, str]
) -> None:
    graphics = GraphicsSettings(tuple(({"vkd3d_fps": "120"} | extra).items()))
    plan = resolve(host, validate_installation(reviewed_proton), Backend.UMU, graphics, set())
    assert dict(plan.environment.entries)["VKD3D_FRAME_RATE"] == "120"


@pytest.mark.parametrize(
    ("extra", "occupied", "message"),
    [
        ({"dxvk_fps": "60"}, set(), "only one typed FPS limiter"),
        ({"dxvk_fps": "0"}, set(), "ProtonFixes mirrors"),
        ({"mangohud": "on", "mangohud_fps": "60"}, set(), "only one typed FPS limiter"),
        ({"gamescope": "on", "gamescope_fps": "60"}, set(), "only one typed FPS limiter"),
        ({}, {"VKD3D_FRAME_RATE"}, "VKD3D_FRAME_RATE"),
        ({}, {"PROTON_FRAME_RATE"}, "PROTON_FRAME_RATE"),
        ({}, {"DXVK_CONFIG"}, "external DXVK configuration"),
        ({}, {"MANGOHUD_FPS_LIMIT"}, "MANGOHUD_FPS_LIMIT"),
    ],
)
def test_frame_rate_conflicts_are_reported(
    host: Host, reviewed_proton: Path, extra: dict[str, str], occupied: set[str], message: str
) -> None:
    graphics = GraphicsSettings(tuple(({"vkd3d_fps": "120"} | extra).items()))
    with pytest.raises(ValueError, match=message):
        resolve(host, validate_installation(reviewed_proton), Backend.UMU, graphics, occupied)


def test_unknown_contract_does_not_emit_override(host: Host, proton_tree: Path) -> None:
    with pytest.raises(ValueError, match="Bundled graphics component contract unverified"):
        resolve(
            host,
            validate_installation(proton_tree),
            Backend.UMU,
            GraphicsSettings((("vkd3d_fps", "120"),)),
            set(),
        )


@pytest.mark.parametrize("fps", ["-1", "60.5", "1001"])
def test_limiter_requires_bounded_integer(fps: str) -> None:
    with pytest.raises(ValueError, match="vkd3d_fps"):
        GraphicsSettings((("vkd3d_fps", fps),))
    assert catalog()["vkd3d_fps"]["bounds"] == ("0", "1000")
