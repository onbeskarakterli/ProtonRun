"""Sparse graphics preferences and portable capability reports."""

from dataclasses import dataclass
from enum import StrEnum

from protonrun.core.graphics_options import OPTIONS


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
    return key in OPTIONS and OPTIONS[key].accepts(value)


class State(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Capability:
    state: State
    reason: str
