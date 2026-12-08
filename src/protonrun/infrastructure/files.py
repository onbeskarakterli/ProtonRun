"""Private file access, interprocess locking and durable replacements on Linux."""

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from errno import EACCES
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from tempfile import NamedTemporaryFile


class CommitUncertain(OSError):
    """The replacement is visible, but syncing its directory failed."""


class UnsafeStorage(PermissionError):
    """Existing storage fails the ownership or permissions policy."""


def require_owned(path: Path, info: os.stat_result, disallowed_mode: int) -> None:
    if info.st_uid != os.geteuid():
        raise UnsafeStorage(EACCES, "Storage must be owned by the effective user", path)
    if info.st_mode & disallowed_mode:
        raise UnsafeStorage(EACCES, "Storage permissions are unsafe", path)


def check_parent(path: Path) -> None:
    info = path.parent.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise UnsafeStorage(EACCES, "Storage parent must be a real directory", path.parent)
    require_owned(path.parent, info, 0o022)


def open_regular(path: Path, flags: int) -> int:
    descriptor = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("Storage path must be a regular file")
        require_owned(path, info, 0o7177)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def read_file(path: Path) -> bytes | None:
    try:
        check_parent(path)
        descriptor = open_regular(path, os.O_RDONLY)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        return stream.read()


def lock_exclusive(descriptor: int, *, blocking: bool) -> None:
    flock(descriptor, LOCK_EX if blocking else LOCK_EX | LOCK_NB)


@contextmanager
def locked(path: Path, *, blocking: bool = True) -> Iterator[int]:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_parent(path)
    descriptor = open_regular(path.with_name(path.name + ".lock"), os.O_CREAT | os.O_RDWR)
    try:
        lock_exclusive(descriptor, blocking=blocking)
        yield descriptor
    finally:
        os.close(descriptor)


def sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def replace_file(path: Path, data: bytes) -> None:
    temp: Path | None = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        temp = None
        try:
            sync_directory(path.parent)
        except OSError as error:
            raise CommitUncertain("Replacement published but directory sync failed") from error
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
