"""Prefix policies and resolved locations. No operation creates a prefix."""

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from os import fsencode
from pathlib import Path

from protonrun.core.executables import Executable, validate_absolute


class PrefixMode(StrEnum):
    SHARED = "shared"
    CUSTOM = "custom"
    ISOLATED = "isolated"


class PrefixOwner(StrEnum):
    MANAGED = "managed"
    EXTERNAL = "external"


@dataclass(frozen=True)
class PrefixPaths:
    compatibility_root: Path | None = None
    wine_prefix: Path | None = None

    def __post_init__(self) -> None:
        for location in (self.compatibility_root, self.wine_prefix):
            if location is not None:
                validate_absolute(location)


@dataclass(frozen=True)
class PrefixPolicy:
    mode: PrefixMode = PrefixMode.SHARED
    owner: PrefixOwner = PrefixOwner.MANAGED
    paths: PrefixPaths = PrefixPaths()

    def __post_init__(self) -> None:
        explicit = self.paths != PrefixPaths()
        if self.mode == PrefixMode.ISOLATED and (explicit or self.owner != PrefixOwner.MANAGED):
            raise ValueError("Isolated policies use managed locations")
        if not explicit and (self.mode == PrefixMode.CUSTOM or self.owner == PrefixOwner.EXTERNAL):
            raise ValueError("Custom or external prefixes require an explicit path")

    def resolve(self, managed_root: Path, executable: Executable) -> PrefixPaths:
        if self.paths != PrefixPaths():
            return self.paths
        root = managed_root / "shared"
        if self.mode == PrefixMode.ISOLATED:
            identity = sha256(fsencode(executable.path)).hexdigest()
            root = managed_root / "isolated" / identity
        return PrefixPaths(root, root / "pfx")


class ObservedPrefixOwner(StrEnum):
    MANAGED = "managed"
    EXTERNAL = "external"


@dataclass(frozen=True)
class VerifiedPrefixOwnership:
    """Path-bound result supplied by a future filesystem ownership verifier."""

    paths: PrefixPaths
    owner: ObservedPrefixOwner

    def covers_managed(self, paths: PrefixPaths) -> bool:
        return (
            paths != PrefixPaths()
            and self.paths == paths
            and self.owner is ObservedPrefixOwner.MANAGED
        )


@dataclass(frozen=True)
class PrefixAdoptionAuthorization:
    """Explicit approval to request adoption of these exact locations."""

    paths: PrefixPaths

    def covers(self, paths: PrefixPaths) -> bool:
        return paths != PrefixPaths() and self.paths == paths
