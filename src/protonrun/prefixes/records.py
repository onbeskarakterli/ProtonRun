"""Authenticated local prefix records bound to physical directory identity."""

import hmac
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from secrets import token_bytes

from protonrun.core.installations import Installation
from protonrun.core.prefixes import ObservedPrefixOwner, VerifiedPrefixOwnership
from protonrun.core.settings import Backend
from protonrun.infrastructure.files import locked, read_file, replace_file
from protonrun.prefixes.inspection import Inspection


@dataclass(frozen=True)
class Binding:
    installation: str
    build: str
    backend: str

    @classmethod
    def selected(cls, installation: Installation, backend: Backend) -> "Binding":
        return cls(installation.identity, installation.build, backend.value)


@dataclass(frozen=True)
class Record:
    binding: Binding
    managed: bool
    marker: str | None = None

    def evidence(self, inspection: Inspection) -> VerifiedPrefixOwnership:
        owner = ObservedPrefixOwner.MANAGED if self.managed else ObservedPrefixOwner.EXTERNAL
        return VerifiedPrefixOwnership(inspection.paths, owner)


def payload(prefix: Inspection, record: Record) -> dict[str, object]:
    return {
        "schema": 1,
        "compatibility_root": str(prefix.paths.compatibility_root),
        "wine_prefix": str(prefix.paths.wine_prefix),
        "identity": list(prefix.identity),
        "binding": asdict(record.binding),
        "managed": record.managed,
        "marker": record.marker,
    }


def serialized(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def read_key(root: Path) -> bytes | None:
    secret = read_file(root / "ownership.key")
    if secret is not None and len(secret) != 32:
        raise ValueError("Invalid local prefix ownership key")
    return secret


def key_for_write(root: Path) -> bytes:
    path = root / "ownership.key"
    with locked(path):
        secret = read_key(root)
        if secret is None:
            secret = token_bytes(32)
            replace_file(path, secret)
        return secret


def record_path(root: Path, prefix: Inspection) -> Path:
    return root / f"{prefix.key}.json"


def marker_path(prefix: Inspection) -> Path:
    root = prefix.paths.compatibility_root
    assert root is not None
    return root / ".protonrun-owner"


def claim(prefix: Inspection, binding: Binding) -> Record:
    path = marker_path(prefix)
    if read_file(path) is not None:
        raise ValueError("An existing prefix ownership marker cannot be overwritten")
    token = token_bytes(32).hex()
    replace_file(path, token.encode("ascii"))
    return Record(binding, True, token)


def write_record(root: Path, prefix: Inspection, record: Record) -> None:
    data = payload(prefix, record)
    signature = hmac.digest(key_for_write(root), serialized(data), "sha256").hex()
    replace_file(record_path(root, prefix), serialized({"data": data, "signature": signature}))


def read_record(root: Path, prefix: Inspection) -> Record | None:
    raw = read_file(record_path(root, prefix))
    if raw is None:
        return None
    try:
        return verified_record(raw, read_key(root), prefix)
    except (ValueError, KeyError, TypeError):
        raise ValueError("Unverified prefix record; review its ownership and location") from None


def verified_record(raw: bytes, secret: bytes | None, prefix: Inspection) -> Record:
    document = json.loads(raw)
    data = document["data"]
    signature = document["signature"]
    if secret is None or not isinstance(signature, str):
        raise ValueError("Missing ownership authentication")
    expected = hmac.digest(secret, serialized(data), "sha256").hex()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("Invalid ownership authentication")
    record = Record(Binding(**data["binding"]), data["managed"], data["marker"])
    if type(record.managed) is not bool or data != payload(prefix, record):
        raise ValueError("Ownership record is for a different prefix identity")
    if record.managed and not marker_matches(prefix, record.marker):
        raise ValueError("Prefix ownership marker is missing or changed")
    return record


def marker_matches(prefix: Inspection, marker: str | None) -> bool:
    return isinstance(marker, str) and read_file(marker_path(prefix)) == marker.encode("ascii")
