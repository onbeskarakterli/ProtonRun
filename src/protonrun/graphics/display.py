"""Observe session evidence without depending on a particular compositor."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from protonrun.core.graphics import Capability, State


@dataclass(frozen=True)
class Display:
    session: str
    wayland: Capability
    xwayland: Capability
    hdr: Capability
    gamescope_session: bool = False
    x11_endpoint_indicated: bool = False


def display(host: Mapping[str, str]) -> Display:
    declared = host.get("XDG_SESSION_TYPE", "").lower()
    wayland = wayland_socket(host)
    if wayland or declared == "wayland":
        session = "wayland"
    elif declared == "x11" or host.get("DISPLAY"):
        session = "x11"
    else:
        session = "headless" if declared == "tty" else "unknown"
    return Display(
        session,
        Capability(State.SUPPORTED, "Wayland socket observed")
        if wayland
        else Capability(State.UNAVAILABLE, "No Wayland socket observed"),
        Capability(State.UNKNOWN, "DISPLAY is set in Wayland; X server identity is unverified")
        if session == "wayland" and host.get("DISPLAY")
        else Capability(State.UNAVAILABLE, "No XWayland endpoint indicated"),
        Capability(State.UNKNOWN, "Display, compositor and runtime HDR support are unverified"),
        any(
            host.get(name) == "gamescope" for name in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP")
        ),
        bool(host.get("DISPLAY")),
    )


def wayland_socket(host: Mapping[str, str]) -> bool:
    wayland_name = host.get("WAYLAND_DISPLAY")
    runtime = host.get("XDG_RUNTIME_DIR")
    socket = Path(wayland_name) if wayland_name else None
    if socket is not None and not socket.is_absolute():
        socket = Path(runtime) / socket if runtime and Path(runtime).is_absolute() else None
    return socket is not None and socket.is_socket()
