"""Create empty prefix directories without following path components."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from protonrun.core.prefixes import PrefixPaths

DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def open_component(parent: int, name: str, *, create: bool) -> int:
    try:
        return os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
    except FileNotFoundError:
        if not create:
            raise
    try:
        os.mkdir(name, 0o700, dir_fd=parent)
    except FileExistsError:
        pass
    return os.open(name, DIRECTORY_FLAGS, dir_fd=parent)


@contextmanager
def directory(path: Path, *, parents: bool = False) -> Iterator[int]:
    descriptor = os.open(path.anchor, DIRECTORY_FLAGS)
    try:
        for name in path.parts[1:]:
            child = open_component(descriptor, name, create=parents)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def make_empty(paths: PrefixPaths, *, managed_root: Path) -> None:
    root, wine = paths.compatibility_root, paths.wine_prefix
    assert root is not None and wine is not None
    with directory(root.parent, parents=root.is_relative_to(managed_root.resolve())) as parent:
        os.mkdir(root.name, 0o700, dir_fd=parent)
        if wine != root:
            with directory(root) as prefix:
                os.mkdir("pfx", 0o700, dir_fd=prefix)


def make_nested_prefix(root: Path) -> None:
    with directory(root) as prefix:
        os.mkdir("pfx", 0o700, dir_fd=prefix)
