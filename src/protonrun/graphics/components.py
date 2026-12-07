"""Discover optional graphics tools and their installed versions."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from shutil import which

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


def find(name: str, path: str) -> str | None:
    executable = which(name, path=path)
    return str(Path(executable).absolute()) if executable else None


def version(executable: str | None) -> str | None:
    if executable is None:
        return None
    try:
        process = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            timeout=2,
            check=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(
        r"\b[vV]?(\d+\.\d+(?:\.\d+)?(?:[-+][\w.-]+)?)\b", process.stdout + "\n" + process.stderr
    )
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
    if not versions:
        return Components(mango, gamemode, scope)
    requested = {"mangohud", "gamemode", "gamescope"} if versions is True else versions
    return Components(
        mango,
        gamemode,
        scope,
        version(mango) if "mangohud" in requested else None,
        version(find("gamemoded", path)) if "gamemode" in requested else None,
        version(scope) if "gamescope" in requested else None,
    )
