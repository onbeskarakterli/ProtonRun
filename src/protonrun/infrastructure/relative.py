"""Directory-relative file access for mutable Linux directory trees."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from stat import S_ISREG

from protonrun.infrastructure.files import lock_exclusive

DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def directory_at(start: int, parts: tuple[str, ...]) -> Iterator[int]:
    current = os.dup(start)
    try:
        for part in parts:
            if part in {"", ".", ".."} or "/" in part:
                raise ValueError("Unsafe directory component")
            next_fd = os.open(part, DIRECTORY, dir_fd=current)
            os.close(current)
            current = next_fd
        yield current
    finally:
        os.close(current)


@contextmanager
def open_directory(path: Path, *, exclusive: bool = False) -> Iterator[int]:
    if path.anchor != "/" or ".." in path.parts:
        raise ValueError("Expected an absolute directory path")
    root = os.open("/", DIRECTORY)
    try:
        with directory_at(root, path.parts[1:]) as descriptor:
            if exclusive:
                lock_exclusive(descriptor, blocking=False)
            yield descriptor
    finally:
        os.close(root)


def read_at(parent: int, name: str, limit: int) -> tuple[bytes, os.stat_result] | None:
    try:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("Target is not a single-link regular file")
        if before.st_size > limit:
            raise ValueError("Target exceeds the file size limit")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        current = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if (
            after.st_ctime_ns != before.st_ctime_ns
            or (after.st_dev, after.st_ino) != (current.st_dev, current.st_ino)
            or current.st_ctime_ns != after.st_ctime_ns
            or len(data) != before.st_size
        ):
            raise ValueError("Target changed while it was being read")
        if os.listxattr(stream.fileno()):
            raise ValueError("Target has extended attributes that cannot be restored")
        return data, before
