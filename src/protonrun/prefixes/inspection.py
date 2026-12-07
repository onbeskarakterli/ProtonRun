"""Read-only prefix inspection and canonical resource identity."""

import json
import os
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from stat import S_ISDIR, S_ISLNK, S_ISREG

from protonrun.core.executables import resolve_executable
from protonrun.core.prefixes import PrefixPaths


class Layout(StrEnum):
    MISSING = "missing"
    EMPTY = "empty"
    NESTED = "nested"
    STANDALONE = "standalone"
    SELF_LINK = "self-link"
    INVALID = "invalid"


@dataclass(frozen=True)
class Inspection:
    paths: PrefixPaths
    layout: Layout
    identity: tuple[str, ...]
    prefix_version: str | None

    @property
    def key(self) -> str:
        # Distinct spellings of a Wine prefix share a lease.
        return sha256(os.fsencode(str(self.paths.wine_prefix))).hexdigest()


def identity(path: Path) -> str:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "missing"
    return f"{info.st_dev}:{info.st_ino}:{info.st_uid}:{info.st_mode}"


def paths_for(request: PrefixPaths) -> tuple[Path, Path]:
    root, wine = request.compatibility_root, request.wine_prefix
    if root is None:
        if wine is None:
            raise ValueError("A prefix path is required")
        found = resolve_executable(wine)
        root = found.parent if found.name == "pfx" else found
        return root, found
    root = resolve_executable(root)
    if wine is not None:
        if wine.is_symlink() and wine.name == "pfx":
            raise ValueError("Explicit pfx directory must not be a symbolic link")
        return root, resolve_executable(wine)
    if (root / "system.reg").is_file() and not normal_dir(root / "pfx"):
        return root, root
    return root, root / "pfx"


def normal_dir(path: Path) -> bool:
    try:
        return S_ISDIR(path.lstat().st_mode)
    except FileNotFoundError:
        return False


def regular_file(path: Path) -> bool:
    try:
        return S_ISREG(path.lstat().st_mode)
    except FileNotFoundError:
        return False


def complete(wine: Path) -> bool:
    return normal_dir(wine / "drive_c") and regular_file(wine / "system.reg")


def existing_layout(root: Path, wine: Path) -> Layout:
    nested = root / "pfx"
    if nested.is_symlink():
        if is_self_link(root, wine, nested):
            return Layout.SELF_LINK
        return Layout.INVALID
    if wine == nested and complete(nested) and not regular_file(root / "system.reg"):
        return Layout.NESTED
    if wine == root and complete(root) and not nested.exists():
        return Layout.STANDALONE
    if is_empty(root, wine):
        return Layout.EMPTY
    return Layout.INVALID


def is_self_link(root: Path, wine: Path, nested: Path) -> bool:
    return wine == root and nested.readlink() == Path(".") and complete(root)


def is_empty(root: Path, wine: Path) -> bool:
    contents = set(root.iterdir()) - {root / ".protonrun-owner"}
    if wine == root:
        return not contents
    if wine != root / "pfx":
        return False
    return not contents or (contents == {wine} and normal_dir(wine) and not any(wine.iterdir()))


def inspect(request: PrefixPaths) -> Inspection:
    root, wine = paths_for(request)
    stamps = (identity(root), identity(wine))
    layout = Layout.INVALID
    if stamps[0] == "missing" and wine in (root, root / "pfx"):
        layout = Layout.MISSING
    elif normal_dir(root):
        layout = existing_layout(root, wine)
    return Inspection(PrefixPaths(root, wine), layout, stamps, prefix_version(root))


def prefix_version(root: Path) -> str | None:
    version = root / "version"
    if not regular_file(version):
        return None
    with version.open(encoding="utf-8", errors="replace") as stream:
        return stream.readline(128).strip() or None


def state_digest(prefix: Inspection) -> str:
    """Bind external authorization to the inspected tree metadata."""
    root = prefix.paths.compatibility_root
    assert root is not None
    digest = sha256(repr(prefix).encode())
    for directory, children, files in os.walk(root, followlinks=False, onerror=raise_walk_error):
        children.sort()
        for name in sorted(children + files):
            path = Path(directory) / name
            info = path.lstat()
            fields = (
                str(path.relative_to(root)),
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
                str(path.readlink()) if S_ISLNK(info.st_mode) else None,
            )
            digest.update(json.dumps(fields, ensure_ascii=True).encode())
    return digest.hexdigest()


def raise_walk_error(error: OSError) -> None:
    raise error
