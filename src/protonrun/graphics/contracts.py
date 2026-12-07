"""Version-scoped Proton variables and verified component options."""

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
}
GE_ONLY = {"wayland", "hdr", "ntsync"}
COMPONENT_OPTIONS = {
    "dxvk_hud": "DXVK_HUD",
    "dxvk_fps": "DXVK_CONFIG",
    "vkd3d_cache": "VKD3D_SHADER_CACHE_PATH",
}


def entry_point(path: Path) -> bytes:
    try:
        with path.open("rb") as stream:
            return stream.read(1024 * 1024)
    except OSError:
        return b""


def contracts(installation: Installation) -> dict[str, Capability]:
    ge = installation.version == "GE-Proton11-17"
    valve = installation.version in {"Proton 10.0", "Proton-10.0"}
    source = entry_point(installation.executable)
    return {
        option: contract(name, source, ge or (valve and option not in GE_ONLY))
        for option, name in PROTON_OPTIONS.items()
    } | {
        option: Capability(State.SUPPORTED, "Documented DXVK or VKD3D-Proton option")
        if ge or valve
        else Capability(State.UNKNOWN, "Bundled graphics component contract unverified")
        for option in COMPONENT_OPTIONS
    }


def contract(name: str, source: bytes, verified: bool) -> Capability:
    if not verified or not source:
        return Capability(State.UNKNOWN, "Proton build contract unverified")
    if f'"{name}"'.encode() not in source:
        return Capability(State.UNSUPPORTED, f"Selected Proton script has no {name} contract")
    return Capability(State.SUPPORTED, f"Selected Proton script recognizes {name}")


def proton_value(option: str, value: str) -> str:
    if option in {"esync", "fsync", "ntsync"}:
        return "1"
    return "0" if value == "off" else "1"
