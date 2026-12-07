"""Versioned JSON documents backed by locked, atomic updates."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import TypeAlias

from protonrun.infrastructure.files import locked, read_file, replace_file

Document: TypeAlias = dict[str, object]
SCHEMA_VERSION = 1


class StorageError(ValueError):
    """A document is malformed or cannot be processed safely."""


class UnsupportedSchema(StorageError):
    """The stored schema is outside the supported range."""


def object_value(value: object, field: str) -> Document:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise StorageError(f"{field} must be an object")
    return value


def check_fields(value: Document, allowed: set[str], field: str) -> None:
    if value.keys() - allowed:
        raise StorageError(f"{field} contains unexpected fields")


def unique_object(items: list[tuple[str, object]]) -> Document:
    result: Document = {}
    for key, value in items:
        if key in result:
            raise StorageError("Duplicate JSON object key")
        result[key] = value
    return result


def invalid_constant(_value: str) -> object:
    raise StorageError("Non-finite JSON numbers are invalid")


def decode(raw: bytes, *, latest: int = SCHEMA_VERSION) -> tuple[int, Document]:
    try:
        value = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=invalid_constant
        )
    except UnicodeDecodeError:
        raise StorageError("Configuration must be UTF-8") from None
    except json.JSONDecodeError as error:
        raise StorageError(f"Malformed JSON at line {error.lineno}, column {error.colno}") from None
    body = object_value(value, "Document")
    schema = body.get("schema_version")
    if type(schema) is not int:
        raise StorageError("schema_version must be an integer")
    if not 0 <= schema <= latest:
        raise UnsupportedSchema(f"Unsupported JSON schema version {schema}")
    if schema == 0:
        return schema, {key: item for key, item in body.items() if key != "schema_version"}
    check_fields(body, {"schema_version", "data"}, "Document")
    return schema, object_value(body.get("data"), "data")


def encode(
    value: Document, validate: Callable[[Document], object], schema: int = SCHEMA_VERSION
) -> bytes:
    validate(value)
    try:
        contents = json.dumps(
            {"schema_version": schema, "data": value},
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        )
        return (contents + "\n").encode("utf-8")
    except (TypeError, ValueError):
        raise StorageError("Document cannot be encoded as UTF-8 JSON") from None


class JsonStore:
    """Shared persistence for settings, profiles and recent history."""

    def __init__(
        self, path: Path, *, has_graphics: Callable[[Document], bool] | None = None
    ) -> None:
        self.path = path
        self.has_graphics = has_graphics

    def decode(self, raw: bytes) -> tuple[int, Document]:
        return decode(raw, latest=2 if self.has_graphics is not None else SCHEMA_VERSION)

    def encode(
        self, body: Document, validate: Callable[[Document], object], previous: int
    ) -> bytes:
        revision = (
            2 if self.has_graphics is not None and self.has_graphics(body) else SCHEMA_VERSION
        )
        return encode(body, validate, max(previous, revision))

    @property
    def backup(self) -> Path:
        return self.path.with_name(self.path.name + ".v0.bak")

    def read(self) -> Document:
        raw = read_file(self.path)
        return {} if raw is None else self.decode(raw)[1]

    def update(
        self, transform: Callable[[Document], Document], validate: Callable[[Document], object]
    ) -> None:
        with locked(self.path):
            raw = read_file(self.path)
            schema, current = (SCHEMA_VERSION, {}) if raw is None else self.decode(raw)
            updated = self.encode(transform(current), validate, schema)
            if schema == 0 and raw is not None:
                self.preserve_legacy(raw)
            if updated != raw:
                replace_file(self.path, updated)

    def migrate(self, validate: Callable[[Document], object]) -> None:
        with locked(self.path):
            raw = read_file(self.path)
            if raw is None:
                return
            schema, payload = self.decode(raw)
            if schema == 0:
                updated = self.encode(payload, validate, schema)
                self.preserve_legacy(raw)
                replace_file(self.path, updated)
            else:
                validate(payload)

    def preserve_legacy(self, raw: bytes) -> None:
        saved = read_file(self.backup)
        if saved is None:
            replace_file(self.backup, raw)
        elif saved != raw:
            raise StorageError("Migration backup already exists with different contents")

    def recover(self, validate: Callable[[Document], object]) -> None:
        """Restore a legacy backup only if the current document is missing or invalid."""
        with locked(self.path):
            if self.current_valid(validate):
                raise StorageError("Recovery refused because the current document is valid")
            saved = read_file(self.backup)
            if saved is None:
                raise StorageError("Recovery backup is missing")
            schema, payload = self.decode(saved)
            if schema != 0:
                raise StorageError("Recovery backup does not have the legacy schema")
            updated = self.encode(payload, validate, schema)
            # Preserve the damaged current bytes alongside the restored document.
            damaged = read_file(self.path)
            if damaged is not None:
                self.preserve_damaged(damaged)
            replace_file(self.path, updated)

    def current_valid(self, validate: Callable[[Document], object]) -> bool:
        raw = read_file(self.path)
        if raw is None:
            return False
        try:
            validate(self.decode(raw)[1])
        except UnsupportedSchema:
            raise
        except ValueError:
            return False
        return True

    def preserve_damaged(self, raw: bytes) -> None:
        path = self.path.with_name(self.path.name + ".damaged")
        saved = read_file(path)
        if saved is None:
            replace_file(path, raw)
        elif saved != raw:
            raise StorageError("Recovery copy already exists with different contents")
