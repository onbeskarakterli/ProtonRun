"""Compose child environments without mutating os.environ."""

from collections.abc import Mapping

from protonrun.core.settings import Environment

EXACT = {
    "WINEPREFIX",
    "WINESERVER",
    "WINELOADER",
    "WINEDLLPATH",
    "WINEARCH",
    "GAMEID",
    "STORE",
    "RUNTIMEPATH",
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
    "LD_AUDIT",
    "PROTONPATH",
    "PYTHONHOME",
    "PYTHONPATH",
    "HOME",
    "XDG_DATA_HOME",
    "SteamAppId",
    "SteamGameId",
    "SteamOverlayGameId",
    "PATH",
}
PREFIXES = ("STEAM_COMPAT_", "UMU_", "PROTON_", "PRESSURE_VESSEL_")


# This boundary admits names only. Providers verify build and host compatibility.
GRAPHICS_NAMES = {
    "PROTON_ENABLE_WAYLAND",
    "PROTON_FSR4_UPGRADE",
    "PROTON_FSR4_INDICATOR",
    "FSR4_MODEL",
    "DXIL_SPIRV_CONFIG",
    "PROTON_ENABLE_HDR",
    "PROTON_NO_ESYNC",
    "PROTON_NO_FSYNC",
    "PROTON_NO_NTSYNC",
    "PROTON_DISABLE_NVAPI",
    "DXVK_LOG_LEVEL",
    "DXVK_LOG_PATH",
    "VKD3D_DEBUG",
    "VKD3D_FRAME_RATE",
    "MESA_SHADER_CACHE_DISABLE",
    "VKD3D_SHADER_CACHE_PATH",
    "DRI_PRIME",
    "__NV_PRIME_RENDER_OFFLOAD",
    "__GLX_VENDOR_LIBRARY_NAME",
    "__VK_LAYER_NV_optimus",
    "PROTON_USE_WINED3D",
    "DXVK_HUD",
    "DXVK_CONFIG",
    "VKD3D_CONFIG",
    "WINEDLLOVERRIDES",
    "MANGOHUD",
    "MANGOHUD_CONFIG",
    "MANGOHUD_PRESETSFILE",
}


def reserved(key: str) -> bool:
    return key in EXACT or key.startswith(PREFIXES)


def compose(
    host: Mapping[str, str],
    effective: Environment,
    requirements: dict[str, str],
    *,
    graphics: Environment = Environment(),
) -> dict[str, str]:
    result = {
        key: value
        for key, value in host.items()
        if not reserved(key) or key in {"HOME", "XDG_DATA_HOME", "PATH"}
    }
    for key, value in effective.entries:
        if reserved(key):
            raise ValueError(f"Environment variable {key} is reserved for the launch backend")
        result[key] = value
    provider_values = graphics_values(graphics, effective, requirements)
    return result | provider_values | requirements


def graphics_values(
    graphics: Environment, user: Environment, requirements: dict[str, str]
) -> dict[str, str]:
    user_names = {name for name, _ in user.entries}
    for name, _ in graphics.entries:
        if name not in GRAPHICS_NAMES or name in requirements:
            raise ValueError(f"Graphics contribution {name} is not permitted")
        if name in user_names:
            raise ValueError(f"Graphics contribution {name} conflicts with user settings")
    return dict(graphics.entries)
