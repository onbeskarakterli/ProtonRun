"""Typed settings and deterministic launch resolution."""

import re
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from pathlib import Path

from protonrun.core.executables import Executable, validate_absolute
from protonrun.core.graphics import GraphicsSettings
from protonrun.core.prefixes import PrefixPolicy

ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class Backend(StrEnum):
    UMU = "umu"
    DIRECT = "direct"


class Unset(Enum):
    VALUE = 0


UNSET = Unset.VALUE


@dataclass(frozen=True)
class ProtonSelection:
    version: str | None = None

    def __post_init__(self) -> None:
        if self.version is not None and (not self.version.strip() or "\0" in self.version):
            raise ValueError("Proton version must be a nonempty identifier")

    def unavailable(self, known_versions: set[str]) -> bool:
        return self.version is not None and self.version not in known_versions


@dataclass(frozen=True)
class Environment:
    entries: tuple[tuple[str, str], ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        names = set()
        for name, value in self.entries:
            if not ENV_NAME.fullmatch(name) or name in names:
                raise ValueError("Invalid or duplicate environment variable name")
            if "\0" in value:
                raise ValueError("An environment variable value contains a NUL character")
            names.add(name)


@dataclass(frozen=True)
class LaunchOptions:
    """A sparse profile or invocation override. None inherits except for the directory."""

    backend: Backend | None = None
    proton: ProtonSelection | None = None
    prefix: PrefixPolicy | None = None
    arguments: tuple[str, ...] | None = field(default=None, repr=False)
    working_directory: Path | None | Unset = UNSET
    environment: Environment | None = None
    capture_logs: bool | None = None
    graphics: GraphicsSettings = GraphicsSettings()

    def __post_init__(self) -> None:
        validate_launch_fields(self.arguments, self.working_directory)


@dataclass(frozen=True)
class LaunchSettings:
    backend: Backend = Backend.UMU
    proton: ProtonSelection = ProtonSelection()
    prefix: PrefixPolicy = PrefixPolicy()
    arguments: tuple[str, ...] = field(default=(), repr=False)
    working_directory: Path | None = None
    environment: Environment = Environment()
    capture_logs: bool = True
    graphics: GraphicsSettings = GraphicsSettings()

    def __post_init__(self) -> None:
        validate_launch_fields(self.arguments, self.working_directory)


def validate_launch_fields(
    arguments: tuple[str, ...] | None, working_directory: Path | None | Unset
) -> None:
    if arguments is not None and any("\0" in argument for argument in arguments):
        raise ValueError("A launch argument contains a NUL character")
    if isinstance(working_directory, Path):
        validate_absolute(working_directory)


@dataclass(frozen=True)
class ApplicationSettings:
    defaults: LaunchSettings = LaunchSettings()
    proton_search_paths: tuple[Path, ...] = ()

    def __post_init__(self) -> None:
        for path in self.proton_search_paths:
            validate_absolute(path)


@dataclass(frozen=True)
class Profile:
    executable: Executable
    options: LaunchOptions = LaunchOptions()


@dataclass(frozen=True)
class LaunchRequest:
    executable: Executable
    overrides: LaunchOptions = LaunchOptions()

    def effective(
        self, settings: ApplicationSettings, profile: Profile | None = None
    ) -> LaunchSettings:
        base = settings.defaults
        if profile is not None:
            if profile.executable != self.executable:
                raise ValueError("The profile belongs to a different executable")
            base = apply_options(base, profile.options)
        return apply_options(base, self.overrides)


def apply_options(base: LaunchSettings, options: LaunchOptions) -> LaunchSettings:
    return LaunchSettings(
        backend=base.backend if options.backend is None else options.backend,
        proton=base.proton if options.proton is None else options.proton,
        prefix=base.prefix if options.prefix is None else options.prefix,
        arguments=base.arguments if options.arguments is None else options.arguments,
        working_directory=(
            base.working_directory
            if isinstance(options.working_directory, Unset)
            else options.working_directory
        ),
        environment=base.environment if options.environment is None else options.environment,
        capture_logs=base.capture_logs if options.capture_logs is None else options.capture_logs,
        graphics=base.graphics.override(options.graphics),
    )
