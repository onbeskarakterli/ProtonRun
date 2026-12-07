"""Private, verified snapshots before approved external prefix changes."""

import os
import shutil
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from tempfile import mkdtemp

from protonrun.infrastructure.files import check_parent, replace_file, sync_directory
from protonrun.prefixes.inspection import Inspection, raise_walk_error, state_digest
from protonrun.prefixes.records import serialized
from protonrun.prefixes.snapshot import Entry, capture


def flush_tree(root: Path) -> None:
    for directory, _, files in os.walk(root, topdown=False, onerror=raise_walk_error):
        for name in files:
            flush_file(Path(directory) / name)
        sync_directory(Path(directory))


def flush_file(path: Path) -> None:
    if not path.is_symlink():
        with path.open("rb") as stream:
            os.fsync(stream.fileno())


def verify_copy(original: dict[str, Entry], copied: dict[str, Entry]) -> None:
    if original.keys() != copied.keys():
        raise ValueError("Prefix backup entries differ from the approved prefix")
    if any(not entry.equivalent(copied[name]) for name, entry in original.items()):
        raise ValueError("Prefix backup contents or metadata differ from the approved prefix")


def backup(prefix: Inspection, destination: Path, expected_digest: str) -> Path:
    source = prefix.paths.compatibility_root
    assert source is not None
    if destination.resolve().is_relative_to(source):
        raise ValueError("Prefix backups must be stored outside the prefix")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_parent(destination / "backup")
    stage = Path(mkdtemp(prefix=".pending-", dir=destination))
    try:
        tree = stage / "prefix"
        copied_source = capture(source, tree)
        if state_digest(prefix, copied_source) != expected_digest:
            raise ValueError("Prefix changed before or during backup; request a fresh inspection")
        verify_copy(copied_source, capture(tree))
        manifest = {
            "schema": 1,
            "source": str(source),
            "approved_digest": expected_digest,
            "entries": {name: asdict(entry) for name, entry in sorted(copied_source.items())},
        }
        replace_file(stage / "manifest.json", serialized(manifest))
        flush_tree(stage)
        if state_digest(prefix) != expected_digest:
            raise ValueError("Prefix changed during backup; request a fresh inspection")
        completed = stage.with_name(f"{prefix.key[:16]}-{stage.name.removeprefix('.pending-')}")
        stage.rename(completed)
        sync_directory(destination)
        return completed
    finally:
        if stage.exists():
            # A cleanup error must not mask the verification or disk failure.
            with suppress(OSError):
                shutil.rmtree(stage)
