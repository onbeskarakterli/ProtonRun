"""Values shared by discovery, prefix compatibility checks and launch adapters."""

from dataclasses import dataclass
from pathlib import Path

from protonrun.core.settings import Backend


@dataclass(frozen=True)
class Installation:
    root: Path
    version: str
    build: str
    order: tuple[int, ...]
    prefix_version: str
    backends: frozenset[Backend]

    @property
    def identity(self) -> str:
        return str(self.root)

    @property
    def executable(self) -> Path:
        return self.root / "proton"
