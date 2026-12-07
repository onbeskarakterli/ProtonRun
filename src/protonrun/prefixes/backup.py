"""Private, recoverable snapshots before approved external prefix changes."""

import os
import shutil
from pathlib import Path
from stat import S_ISDIR, S_ISLNK, S_ISREG
from tempfile import mkdtemp

from protonrun.infrastructure.files import check_parent, sync_directory
from protonrun.prefixes.inspection import Inspection, raise_walk_error, state_digest


def check_entries(root: Path) -> None:
    for directory, children, files in os.walk(root, followlinks=False, onerror=raise_walk_error):
        for name in children + files:
            mode = (Path(directory) / name).lstat().st_mode
            if not (S_ISDIR(mode) or S_ISREG(mode) or S_ISLNK(mode)):
                raise ValueError("Cannot back up a prefix containing special files")


def flush_tree(root: Path) -> None:
    for directory, _, files in os.walk(root, topdown=False, onerror=raise_walk_error):
        for name in files:
            path = Path(directory) / name
            flush_file(path)
        sync_directory(Path(directory))


def flush_file(path: Path) -> None:
    if not path.is_symlink():
        with path.open("rb") as stream:
            os.fsync(stream.fileno())


def backup(prefix: Inspection, destination: Path, expected_digest: str) -> Path:
    source = prefix.paths.compatibility_root
    assert source is not None
    if destination.resolve().is_relative_to(source):
        raise ValueError("Prefix backups must be stored outside the prefix")
    check_entries(source)
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_parent(destination / "backup")
    stage = Path(mkdtemp(prefix=".pending-", dir=destination))
    try:
        shutil.copytree(source, stage / "prefix", symlinks=True)
        if state_digest(prefix) != expected_digest:
            raise ValueError("Prefix changed during backup; request a fresh inspection")
        flush_tree(stage)
        completed = stage.with_name(f"{prefix.key[:16]}-{stage.name.removeprefix('.pending-')}")
        stage.rename(completed)
        sync_directory(destination)
        return completed
    finally:
        if stage.exists():
            shutil.rmtree(stage)
