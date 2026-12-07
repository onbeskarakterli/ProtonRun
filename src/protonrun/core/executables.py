"""Path-based identity for executable selections."""

from dataclasses import dataclass, field
from errno import ELOOP
from os.path import normpath
from pathlib import Path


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
        try:
            canonical = candidate.resolve(strict=True)
        except FileNotFoundError:
            canonical = candidate.resolve(strict=False)
        except RuntimeError as error:
            raise ValueError("Cannot resolve executable symbolic links") from error
        except OSError as error:
            if error.errno != ELOOP:
                raise
            raise ValueError("Cannot resolve executable symbolic links") from error
        return cls(Path(normpath(canonical)), candidate)

    @property
    def missing(self) -> bool:
        return not self.path.is_file()
