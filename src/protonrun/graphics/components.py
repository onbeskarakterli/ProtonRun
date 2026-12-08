"""Discover optional graphics tools and their installed versions."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from shutil import which

from protonrun.graphics.gamescope import help_options

MANGOHUD_LAYERS = frozenset(
    {
        "VK_LAYER_MANGOHUD_overlay",
        "VK_LAYER_MANGOHUD_overlay_x86",
        "VK_LAYER_MANGOHUD_overlay_x86_64",
        "VK_LAYER_MANGOHUD_overlay_aarch64",
        "VK_LAYER_MANGOHUD_overlay_arm",
    }
)


@dataclass(frozen=True)
class Components:
    mangohud: str | None = None
    gamemode: str | None = None
    gamescope: str | None = None
    mangohud_version: str | None = None
    gamemode_version: str | None = None
    gamescope_version: str | None = None
    gamescope_options: dict[str, tuple[str, ...]] | None = None
    mangoapp: str | None = None


def find(name: str, path: str) -> str | None:
    executable = which(name, path=path)
    return str(Path(executable).absolute()) if executable else None


def probe_output(executable: str | None, argument: str) -> str | None:
    if executable is None:
        return None
    try:
        process = subprocess.run(
            [executable, argument],
            capture_output=True,
            timeout=2,
            check=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return process.stdout + "\n" + process.stderr


def parse_version(output: str | None) -> str | None:
    match = re.search(r"\b[vV]?(\d+\.\d+(?:\.\d+)?(?:[-+][\w.-]+)?)\b", output or "")
    return match[1] if match else None


def components(
    path: str,
    *,
    versions: bool | frozenset[str] = False,
    enabled_tools: frozenset[str] | None = None,
) -> Components:
    commands = {"mangohud": "mangohud", "gamemode": "gamemoderun", "gamescope": "gamescope"}
    available = {
        name: find(command, path)
        for name, command in commands.items()
        if enabled_tools is None or name in enabled_tools
    }
    mango = available.get("mangohud")
    gamemode = available.get("gamemode")
    scope = available.get("gamescope")
    app = find("mangoapp", path) if scope is not None else None
    if not versions:
        return Components(mango, gamemode, scope, mangoapp=app)
    requested = {"mangohud", "gamemode", "gamescope"} if versions is True else versions
    scope_version, scope_options = scope_details(scope if "gamescope" in requested else None)
    return Components(
        mango,
        gamemode,
        scope,
        parse_version(probe_output(mango, "--version")) if "mangohud" in requested else None,
        parse_version(probe_output(find("gamemoded", path), "--version"))
        if "gamemode" in requested
        else None,
        scope_version,
        scope_options,
        app,
    )


def scope_details(executable: str | None) -> tuple[str | None, dict[str, tuple[str, ...]] | None]:
    output = probe_output(executable, "--help")
    if output is None:
        return None, None
    banner = next((line for line in output.splitlines() if "version" in line.lower()), None)
    return parse_version(banner), help_options(output)
