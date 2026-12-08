"""Inspect and publish individual game files through pinned directory descriptors."""

import ctypes
import os
from hashlib import sha256
from pathlib import Path
from stat import S_IMODE

from protonrun.infrastructure.files import require_owned
from protonrun.infrastructure.relative import directory_at, read_at
from protonrun.modifications.model import MAX_FILE_BYTES, Change, Identity, parts
from protonrun.modifications.records import content

CANDIDATE = "candidate-file"
NOREPLACE = 1
EXCHANGE = 2


def snapshot(parent: int, name: str) -> tuple[Identity, bytes] | None:
    if any(item != name and item.casefold() == name.casefold() for item in os.listdir(parent)):
        raise ValueError("Game file has a case-insensitive path collision")
    entry = read_at(parent, name, MAX_FILE_BYTES)
    if entry is None:
        return None
    data, info = entry
    require_owned(Path(name), info, 0o7000)
    if info.st_gid != os.getegid():
        raise ValueError("Cannot preserve file group safely")
    return Identity.identify(data, S_IMODE(info.st_mode), info.st_mtime_ns), data


def entry(root: int, path: str) -> tuple[Identity, bytes] | None:
    *ancestors, name = parts(path)
    with directory_at(root, tuple(ancestors)) as parent:
        return snapshot(parent, name)


def identity(item: tuple[Identity, bytes] | None) -> Identity | None:
    return item[0] if item is not None else None


def stage_name(change: Change) -> str:
    return "stage-" + sha256(change.path.encode()).hexdigest()


def rename(source: int, name: str, target: int, destination: str, flags: int) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    rename_at = getattr(libc, "renameat2", None)
    if rename_at is None:
        raise ValueError("Filesystem publication requires Linux renameat2")
    if rename_at(source, os.fsencode(name), target, os.fsencode(destination), flags) != 0:
        raise OSError(ctypes.get_errno(), "Atomic game file publication failed")


def clear(stage: int, name: str) -> None:
    try:
        os.unlink(name, dir_fd=stage)
    except FileNotFoundError:
        return
    os.fsync(stage)


def verify_stage(stage: int, change: Change) -> None:
    stored = identity(snapshot(stage, stage_name(change)))
    if stored is not None and stored not in {change.before, change.after}:
        raise ValueError(f"Preserved unexpected file in modification state: {change.path}")


def clean_staging(stage: int, changes: tuple[Change, ...]) -> None:
    for change in changes:
        verify_stage(stage, change)
    for change in changes:
        clear(stage, stage_name(change))
    clear(stage, CANDIDATE)


def stage_file(stage: int, name: str, value: Identity, data: bytes) -> None:
    descriptor = os.open(
        CANDIDATE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=stage
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fchmod(stream.fileno(), value.mode)
        os.utime(stream.fileno(), ns=(value.modified_ns, value.modified_ns))
        os.fsync(stream.fileno())
    rename(stage, CANDIDATE, stage, name, NOREPLACE)
    os.fsync(stage)


def publish_target(parent: int, name: str, stage: int, change: Change) -> None:
    staged = stage_name(change)
    if change.after is None:
        rename(parent, name, stage, staged, NOREPLACE)
    elif change.before is None:
        rename(stage, staged, parent, name, NOREPLACE)
    else:
        rename(stage, staged, parent, name, EXCHANGE)
    os.fsync(parent)
    os.fsync(stage)
    if identity(snapshot(stage, staged)) != change.before:
        raise ValueError(f"Concurrent change preserved in modification state: {change.path}")
    clear(stage, staged)


def apply_change(root: int, stage: int, workspace: Path, change: Change) -> None:
    *ancestors, name = parts(change.path)
    with directory_at(root, tuple(ancestors)) as parent:
        require_owned(Path("."), os.fstat(parent), 0o022)
        if change.after is not None:
            stage_file(stage, stage_name(change), change.after, content(workspace, change.after))
        if identity(snapshot(parent, name)) != change.before:
            raise ValueError(f"Game file changed after approval: {change.path}")
        publish_target(parent, name, stage, change)
