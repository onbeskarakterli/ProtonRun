"""Private content storage and durable ownership/transaction records."""

import json
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Any

from protonrun.infrastructure.files import read_file, replace_file, sync_directory
from protonrun.modifications.model import Change, Identity, Owned, parts, serialized


def decode_identity(data: dict[str, Any] | None) -> Identity | None:
    return (
        None
        if data is None
        else Identity(data["digest"], data["size"], data["mode"], data["modified_ns"])
    )


def decode_owned(data: dict[str, Any]) -> Owned:
    installed = decode_identity(data["installed"])
    if installed is None:
        raise ValueError("Ownership record lacks installed identity")
    return Owned(data["provider"], data["version"], decode_identity(data["original"]), installed)


def decode_change(data: dict[str, Any]) -> Change:
    return Change(data["path"], decode_identity(data["before"]), decode_identity(data["after"]))


@dataclass(frozen=True)
class Record:
    owned: dict[str, Owned] = field(default_factory=dict)
    pending: tuple[Change, ...] = ()

    def encode(self) -> bytes:
        return serialized({"schema": 1, **asdict(self)})

    @property
    def revision(self) -> str:
        return sha256(self.encode()).hexdigest()


def load(directory: Path) -> Record:
    data = read_file(directory / "record.json")
    if data is None:
        return Record()
    try:
        record = json.loads(data)
        if record["schema"] != 1:
            raise ValueError("Unrecognized modification record")
        owned = {path: decode_owned(value) for path, value in record["owned"].items()}
        for path in owned:
            parts(path)
        return Record(owned, tuple(decode_change(change) for change in record["pending"]))
    except (TypeError, KeyError, ValueError, AttributeError) as error:
        raise ValueError("Invalid modification record; preserve it for recovery") from error


def publish(directory: Path, record: Record) -> None:
    replace_file(directory / "record.json", record.encode())


def save_content(directory: Path, identity: Identity, data: bytes) -> None:
    identity.verify(data)
    path = directory / identity.digest
    existing = read_file(path)
    if existing is None:
        replace_file(path, data)
    else:
        identity.verify(existing)


def content(directory: Path, identity: Identity) -> bytes:
    data = read_file(directory / identity.digest)
    if data is None:
        raise ValueError("Required rollback content is missing")
    identity.verify(data)
    return data


def private_workspace(state: Path, game: str, *, create: bool) -> Path:
    path = state / game
    if create and not path.exists():
        path.mkdir(mode=0o700)
        sync_directory(state)
    return path
