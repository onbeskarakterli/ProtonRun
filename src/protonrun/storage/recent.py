"""Bounded history updated only after a successful launch is reported."""

from pathlib import Path

from protonrun.core.executables import Executable
from protonrun.storage.codecs import dump_executable, load_executable
from protonrun.storage.json_store import Document, JsonStore, StorageError, check_fields

RECENT_LIMIT = 20


def decode_recent(body: Document) -> tuple[Executable, ...]:
    check_fields(body, {"entries"}, "History")
    values = body.get("entries", [])
    if not isinstance(values, list) or len(values) > RECENT_LIMIT:
        raise StorageError("History must be a bounded list of executables")
    entries = tuple(load_executable(value) for value in values)
    if len(set(entries)) != len(entries):
        raise StorageError("Duplicate executable in history")
    return entries


def encode_recent(entries: tuple[Executable, ...]) -> Document:
    return {"entries": [dump_executable(entry) for entry in entries[:RECENT_LIMIT]]}


class Recent:
    def __init__(self, path: Path) -> None:
        self.store = JsonStore(path)

    def load(self) -> tuple[Executable, ...]:
        return decode_recent(self.store.read())

    def record_success(self, executable: Executable) -> None:
        def update(body: Document) -> Document:
            remaining = tuple(entry for entry in decode_recent(body) if entry != executable)
            return encode_recent((executable, *remaining))

        self.store.update(update, decode_recent)

    def remove(self, executable: Executable) -> None:
        def update(body: Document) -> Document:
            entries = tuple(entry for entry in decode_recent(body) if entry != executable)
            return encode_recent(entries)

        self.store.update(update, decode_recent)

    def clear(self) -> None:
        def update(body: Document) -> Document:
            decode_recent(body)
            return encode_recent(())

        self.store.update(update, decode_recent)

    def migrate(self) -> None:
        self.store.migrate(decode_recent)

    def recover(self) -> None:
        self.store.recover(decode_recent)
