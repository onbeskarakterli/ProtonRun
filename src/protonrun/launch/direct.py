"""Command construction for prepared Valve-style Proton builds."""

import re
from collections.abc import Mapping
from pathlib import Path
from shutil import which

from protonrun.core.commands import Command
from protonrun.core.executables import Executable
from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, Environment, LaunchSettings
from protonrun.launch.environment import compose


def plan(
    executable: Executable,
    settings: LaunchSettings,
    installation: Installation,
    paths: PrefixPaths,
    host: Mapping[str, str],
    steam_client: Path | None,
    *,
    graphics: Environment = Environment(),
) -> Command:
    root = paths.compatibility_root
    if (
        Backend.DIRECT not in installation.backends
        or root is None
        or paths.wine_prefix != root / "pfx"
    ):
        raise ValueError("Direct Proton requires a supported build and a nested pfx layout")
    if steam_client is None or not client_available(steam_client):
        raise ValueError(
            "Direct Proton requires a real Steam client directory; supply --steam-client"
        )
    if which("python3", path=host.get("PATH", "")) is None:
        raise ValueError("Direct Proton requires python3 on PATH for its executable script")
    return Command(
        (
            str(installation.executable),
            "waitforexitandrun",
            str(executable.path),
            *settings.arguments,
        ),
        settings.working_directory or executable.path.parent,
        compose(
            host,
            settings.environment,
            {
                **compatibility_environment(installation, root),
                "STEAM_COMPAT_CLIENT_INSTALL_PATH": str(steam_client.resolve(strict=True)),
            },
            graphics=graphics,
        ),
    )


def client_available(path: Path) -> bool:
    return path.is_absolute() and (path / "steam.sh").is_file()


def compatibility_environment(installation: Installation, root: Path) -> dict[str, str]:
    environment = {"STEAM_COMPAT_DATA_PATH": str(root)}
    # This release's ProtonFixes takes the last digit run from the path when
    # no app ID exists. Zero is Proton's no-app default and keeps fixes enabled.
    if installation.version == "GE-Proton11-17" and re.search(r"\d", str(root)) is None:
        environment["SteamAppId"] = "0"
    return environment
