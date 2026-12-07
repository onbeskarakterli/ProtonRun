"""Compose verified Gamescope switches before its argument separator."""

import re

from protonrun.core.graphics import Capability, State

RESOLUTION_FLAGS = {
    "gamescope_internal": ("--nested-width", "--nested-height"),
    "gamescope_output": ("--output-width", "--output-height"),
}
OPTION_FLAGS = {
    "gamescope_refresh": "--nested-refresh",
    "gamescope_fps": "--framerate-limit",
    "gamescope_scaler": "--scaler",
    "gamescope_filter": "--filter",
    "gamescope_cursor_delay": "--hide-cursor-delay",
}
WINDOW_FLAGS = {"windowed": (), "fullscreen": ("--fullscreen",), "borderless": ("--borderless",)}
GAMESCOPE_KEYS = (
    frozenset(RESOLUTION_FLAGS)
    | OPTION_FLAGS.keys()
    | {
        "gamescope_window",
        "gamescope_cursor_grab",
    }
)


def advanced_status(version: str | None) -> Capability:
    if version is not None and re.fullmatch(r"3\.16\.\d+", version):
        return Capability(State.SUPPORTED, "Gamescope 3.16 nested options are documented")
    return Capability(
        State.UNKNOWN, "Advanced switches require a recognized Gamescope 3.16 version"
    )


def arguments(options: dict[str, str]) -> tuple[str, ...]:
    if not options.keys() & GAMESCOPE_KEYS:
        return ()
    if options.get("gamescope") != "on":
        raise ValueError("Gamescope options require gamescope=on")
    if options.get("gamescope_scaler") == "integer" and options.get("gamescope_filter") in {
        "fsr",
        "nis",
    }:
        raise ValueError("Gamescope integer scaling conflicts with the FSR and NIS filters")
    words: list[str] = []
    for key, flags in RESOLUTION_FLAGS.items():
        if key in options:
            width, height = options[key].split("x")
            words.extend((flags[0], width, flags[1], height))
    for key, flag in OPTION_FLAGS.items():
        if key in options:
            words.extend((flag, options[key]))
    words.extend(WINDOW_FLAGS[options.get("gamescope_window", "windowed")])
    if options.get("gamescope_cursor_grab") == "on":
        words.append("--force-grab-cursor")
    return tuple(words)
