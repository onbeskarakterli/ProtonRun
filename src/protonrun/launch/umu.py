"""Command construction for the UMU Launcher 1.4.4 contract."""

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
    *,
    graphics: Environment = Environment(),
) -> Command:
    launcher = which("umu-run", path=host.get("PATH", ""))
    if launcher is None:
        raise ValueError("umu-run is unavailable; install UMU and make it available on PATH")
    if Backend.UMU not in installation.backends or paths.compatibility_root is None:
        raise ValueError("Selected Proton installation or prefix is incompatible with UMU")
    requirements = {
        "PROTONPATH": str(installation.root),
        "WINEPREFIX": str(paths.compatibility_root),
        "PROTON_VERB": "waitforexitandrun",
    }
    return Command(
        (str(Path(launcher).absolute()), str(executable.path), *settings.arguments),
        settings.working_directory or executable.path.parent,
        compose(host, settings.environment, requirements, graphics=graphics),
    )
