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


def help_options(output: str) -> dict[str, tuple[str, ...]] | None:
    flags = {}
    for match in re.finditer(
        r"^[ \t]*(?:-[A-Za-z0-9?],[ \t]*)?(--[a-z][a-z0-9-]*)(?=[ \t]|$)([^\n]*)",
        output,
        re.MULTILINE,
    ):
        flag, description = match.groups()
        values = re.search(r"\(([a-z][a-z0-9_-]*(?:[ \t]*,[ \t]*[a-z][a-z0-9_-]*)*)\)", description)
        flags[flag] = tuple(value.strip() for value in values[1].split(",")) if values else ()
    return flags or None


def required_flags(key: str, value: str | None) -> tuple[str, ...]:
    if key in RESOLUTION_FLAGS:
        return RESOLUTION_FLAGS[key]
    if key == "gamescope_window":
        return WINDOW_FLAGS[value] if value is not None else ("--fullscreen", "--borderless")
    if key == "gamescope_cursor_grab":
        return ("--force-grab-cursor",)
    return (OPTION_FLAGS[key],)


def advanced_status(
    flags: dict[str, tuple[str, ...]] | None, key: str, value: str | None = None
) -> Capability:
    required = required_flags(key, value)
    if not required:
        return Capability(State.SUPPORTED, "Windowed mode adds no Gamescope switch")
    if flags is None:
        return Capability(State.UNKNOWN, "Gamescope --help did not provide option evidence")
    if missing := tuple(flag for flag in required if flag not in flags):
        return Capability(State.UNSUPPORTED, f"Gamescope --help omits {', '.join(missing)}")
    if key in {"gamescope_scaler", "gamescope_filter"}:
        return choice_status(required[0], flags[required[0]], value)
    return Capability(State.SUPPORTED, "Required switches observed in Gamescope --help")


def choice_status(flag: str, advertised: tuple[str, ...], value: str | None) -> Capability:
    if not advertised:
        return Capability(State.UNKNOWN, f"Gamescope --help does not enumerate values for {flag}")
    if value is not None and value not in advertised:
        return Capability(State.UNSUPPORTED, f"Gamescope --help does not advertise {flag} {value}")
    return Capability(
        State.SUPPORTED, f"Gamescope --help advertises {flag}: {', '.join(advertised)}"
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
