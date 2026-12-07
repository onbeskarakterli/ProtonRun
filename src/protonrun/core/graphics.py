"""Sparse graphics preferences and portable capability reports."""

import re
from dataclasses import dataclass
from enum import StrEnum

PCI_ADDRESS = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")
OPTIONS = {
    "gpu": (),
    "wayland": ("on", "off"),
    "hdr": ("experimental", "off"),
    "dxvk_fps": (),
    "dxvk_hud": ("fps", "full", "off"),
    "vkd3d_cache": ("off",),
    "wined3d": ("on", "off"),
    "esync": ("off",),
    "fsync": ("off",),
    "ntsync": ("off",),
    "shader_cache": ("on", "off"),
    "mangohud": ("on", "off"),
    "gamemode": ("on", "off"),
    "gamescope": ("on", "off"),
}


@dataclass(frozen=True)
class GraphicsSettings:
    entries: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        keys = set()
        for key, value in self.entries:
            if key in keys or not valid_option(key, value):
                raise ValueError(f"Invalid or duplicate graphics option: {key}")
            keys.add(key)

    def override(self, other: "GraphicsSettings") -> "GraphicsSettings":
        return GraphicsSettings(tuple((dict(self.entries) | dict(other.entries)).items()))


def valid_option(key: str, value: str) -> bool:
    if key not in OPTIONS:
        return False
    if value == "auto" or value in OPTIONS[key]:
        return True
    if key == "dxvk_fps":
        return value.isascii() and value.isdecimal() and len(value) <= 4 and int(value) <= 1000
    return key == "gpu" and PCI_ADDRESS.fullmatch(value) is not None


class State(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Capability:
    state: State
    reason: str
