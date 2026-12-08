"""Version-scoped Proton variables and verified component options."""

import re
from pathlib import Path

from protonrun.core.graphics import Capability, State
from protonrun.core.installations import Installation

PROTON_OPTIONS = {
    "wayland": "PROTON_ENABLE_WAYLAND",
    "hdr": "PROTON_ENABLE_HDR",
    "wined3d": "PROTON_USE_WINED3D",
    "esync": "PROTON_NO_ESYNC",
    "fsync": "PROTON_NO_FSYNC",
    "ntsync": "PROTON_NO_NTSYNC",
    "nvapi": "PROTON_DISABLE_NVAPI",
}
COMPAT_FLAGS = {
    "wayland": b"wayland",
    "hdr": b"hdr",
    "wined3d": b"wined3d",
    "esync": b"noesync",
    "fsync": b"nofsync",
    "ntsync": b"nontsync",
    "nvapi": b"disablenvapi",
}
GE_11 = re.compile(r"GE-Proton11-\d+")
VALVE_10 = re.compile(r"Proton[- ]10\.0(?:-\d+)?")
GE_ONLY = {"wayland", "hdr", "ntsync"}
COMPONENT_OPTIONS = {
    "dxvk_hud": "DXVK_HUD",
    "dxvk_fps": "DXVK_CONFIG",
    "vkd3d_fps": "VKD3D_FRAME_RATE",
    "vkd3d_cache": "VKD3D_SHADER_CACHE_PATH",
    "dxvk_hud_items": "DXVK_HUD",
    "dxvk_hud_scale": "DXVK_HUD",
    "dxvk_hud_opacity": "DXVK_HUD",
    "dxvk_gpl": "DXVK_CONFIG",
    "dxvk_log": "DXVK_LOG_LEVEL",
    "vkd3d_log": "VKD3D_DEBUG",
}


def entry_point(path: Path) -> bytes:
    try:
        with path.open("rb") as stream:
            return stream.read(1024 * 1024)
    except OSError:
        return b""


def contracts(installation: Installation) -> dict[str, Capability]:
    ge = GE_11.fullmatch(installation.version) is not None
    valve = VALVE_10.fullmatch(installation.version) is not None
    source = entry_point(installation.executable)
    proton = {
        option: contract(option, name, source, ge or (valve and option not in GE_ONLY))
        for option, name in PROTON_OPTIONS.items()
    }
    bundled = proton["wined3d"].state == State.SUPPORTED
    return proton | {
        option: Capability(
            State.SUPPORTED, "Documented bundled component option for this Proton series"
        )
        if bundled
        else Capability(State.UNKNOWN, "Bundled graphics component contract unverified")
        for option in COMPONENT_OPTIONS
    }


def contract(option: str, name: str, source: bytes, scoped: bool) -> Capability:
    if not scoped or not source:
        return Capability(State.UNKNOWN, "Proton build contract unverified")
    variable = name.encode()
    flag = COMPAT_FLAGS[option]
    handler = (
        rb"^[ \t]*(?:if not )?self\.check_environment\([ \t]*"
        rb"['\"]" + variable + rb"['\"][ \t]*,[ \t]*['\"]" + flag + rb"['\"][ \t]*\)"
    )
    if re.search(handler, source, re.M):
        return Capability(State.SUPPORTED, f"Selected Proton script handles {name}")
    if variable in source:
        return Capability(State.UNKNOWN, f"Selected Proton script has an unverified {name} handler")
    return Capability(State.UNSUPPORTED, f"Selected Proton script has no {name} contract")


def proton_value(option: str, value: str) -> str:
    if option in {"esync", "fsync", "ntsync", "nvapi"}:
        return "1"
    return "0" if value == "off" else "1"
