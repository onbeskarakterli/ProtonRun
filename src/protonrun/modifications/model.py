"""Validated values and approval fingerprints for game file operations."""

import json
import re
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import PureWindowsPath

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_FILES = 64
MAX_TOTAL_BYTES = 256 * 1024 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,79}")


def parts(path: str) -> tuple[str, ...]:
    names = tuple(path.split("/"))
    if (
        PureWindowsPath(path).drive
        or any(char in path for char in "\\:\x00")
        or any(not name.isprintable() or name in {"", ".", ".."} for name in names)
    ):
        raise ValueError("Unsafe relative file path")
    return names


def identifier(value: str) -> None:
    if not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid provider or component version identifier")


def serialized(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


@dataclass(frozen=True)
class Identity:
    digest: str
    size: int
    mode: int
    modified_ns: int = 0

    def __post_init__(self) -> None:
        if not SHA256.fullmatch(self.digest) or not 0 <= self.size <= MAX_FILE_BYTES:
            raise ValueError("Invalid file integrity metadata")
        if not 0 <= self.mode <= 0o777:
            raise ValueError("Unsupported file permissions")

    @classmethod
    def identify(cls, data: bytes, mode: int, modified_ns: int = 0) -> "Identity":
        return cls(sha256(data).hexdigest(), len(data), mode, modified_ns)

    def verify(self, data: bytes) -> None:
        if self.identify(data, self.mode, self.modified_ns) != self:
            raise ValueError("Content failed integrity verification")


@dataclass(frozen=True)
class Payload:
    path: str
    data: bytes
    sha256: str
    mode: int = 0o644
    replace_existing: bool = False

    def __post_init__(self) -> None:
        parts(self.path)
        if not self.mode & 0o400:
            raise ValueError("Installed payload must remain readable by its owner")
        Identity(self.sha256, len(self.data), self.mode).verify(self.data)

    @property
    def identity(self) -> Identity:
        return Identity(self.sha256, len(self.data), self.mode)


@dataclass(frozen=True)
class Owned:
    provider: str
    version: str
    original: Identity | None
    installed: Identity

    def __post_init__(self) -> None:
        identifier(self.provider)
        identifier(self.version)


@dataclass(frozen=True)
class Change:
    path: str
    before: Identity | None
    after: Identity | None

    def __post_init__(self) -> None:
        parts(self.path)


@dataclass(frozen=True)
class Plan:
    directory: str
    game: str
    provider: str
    version: str
    action: str
    changes: tuple[Change, ...]
    ownership: tuple[tuple[str, Owned], ...]
    revision: str

    @property
    def approval(self) -> str:
        return sha256(serialized(asdict(self))).hexdigest()


@dataclass(frozen=True)
class Result:
    action: str
    files: int
