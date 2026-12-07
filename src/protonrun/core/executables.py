"""Path-based identity for executable selections."""

from dataclasses import dataclass, field
from errno import ELOOP
from os.path import normpath
from pathlib import Path
from stat import S_ISLNK


def validate_absolute(path: Path) -> None:
    if not path.is_absolute() or "\0" in str(path) or normpath(path) != str(path):
        raise ValueError("Expected a normalized absolute path")


@dataclass(frozen=True)
class Executable:
    path: Path
    selected_path: Path = field(compare=False)

    def __post_init__(self) -> None:
        validate_absolute(self.path)
        if not self.selected_path.is_absolute() or "\0" in str(self.selected_path):
            raise ValueError("Selected path must be absolute")

    @classmethod
    def identify(cls, selection: Path, *, base: Path | None = None) -> "Executable":
        candidate = Path.cwd() / selection if base is None else base / selection
        if not candidate.is_absolute() or "\0" in str(candidate):
            raise ValueError("Invalid executable path")
        return cls(Path(normpath(resolve_executable(candidate))), candidate)

    @property
    def missing(self) -> bool:
        return not self.path.is_file()


def resolve_executable(candidate: Path) -> Path:
    try:
        try:
            return candidate.resolve(strict=True)
        except FileNotFoundError:
            return resolve_missing(candidate, set())
    except RuntimeError as error:
        raise ValueError("Cannot resolve executable symbolic links") from error
    except OSError as error:
        if error.errno != ELOOP:
            raise
        raise ValueError("Cannot resolve executable symbolic links") from error


def resolve_missing(path: Path, active_links: set[Path]) -> Path:
    """Resolve missing components without suppressing other filesystem errors."""
    current = Path(path.anchor)
    for part in path.parts[1:]:
        if part == "..":
            current = current.parent
        else:
            current = resolve_component(current / part, active_links)
    return current


def resolve_component(path: Path, active_links: set[Path]) -> Path:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    if not S_ISLNK(info.st_mode):
        return path
    if path in active_links:
        raise OSError(ELOOP, "Cannot resolve executable symbolic links")
    return resolve_missing(path.parent / path.readlink(), active_links | {path})
