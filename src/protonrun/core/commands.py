"""An executable launch command with sensitive inputs excluded from diagnostics."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Command:
    arguments: tuple[str, ...] = field(repr=False)
    directory: Path
    environment: dict[str, str] = field(repr=False)
