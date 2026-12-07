"""Capture prefix files through open directory descriptors without following links."""

import json
import os
import shutil
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
from stat import S_IMODE, S_ISDIR, S_ISLNK, S_ISREG

from protonrun.prefixes.initialize import DIRECTORY_FLAGS, directory


@dataclass(frozen=True)
class Entry:
    kind: str
    mode: int
    modified: int
    content: str
    identity: tuple[int, ...]

    @classmethod
    def from_stat(cls, kind: str, info: os.stat_result, content: str = "") -> "Entry":
        identity = (
            info.st_dev,
            info.st_ino,
            info.st_uid,
            info.st_gid,
            info.st_size,
            info.st_ctime_ns,
        )
        return cls(kind, S_IMODE(info.st_mode), info.st_mtime_ns, content, identity)

    def equivalent(self, copied: "Entry") -> bool:
        return (self.kind, self.mode, self.modified, self.content) == (
            copied.kind,
            copied.mode,
            copied.modified,
            copied.content,
        )


def fingerprint(entries: dict[str, Entry]) -> str:
    digest = sha256()
    for name, entry in sorted(entries.items()):
        row = (name, entry.kind, entry.mode, entry.modified, entry.content, entry.identity)
        digest.update(json.dumps(row, ensure_ascii=True).encode())
    return digest.hexdigest()


def capture(root: Path, destination: Path | None = None) -> dict[str, Entry]:
    entries: dict[str, Entry] = {}
    with directory(root) as descriptor:
        scan_directory(descriptor, Path("."), entries, destination)
    return entries


def scan_directory(
    descriptor: int, relative: Path, entries: dict[str, Entry], destination: Path | None
) -> None:
    initial = Entry.from_stat("directory", os.fstat(descriptor))
    if destination is not None:
        destination.mkdir(mode=0o700)
    for name in sorted(os.listdir(descriptor)):
        child = relative / name
        output = None if destination is None else destination / name
        scan_entry(descriptor, child, entries, output)
    if initial != Entry.from_stat("directory", os.fstat(descriptor)):
        raise ValueError("Prefix directory changed during snapshot")
    entries[relative.as_posix()] = initial
    if destination is not None:
        preserve_metadata(destination, initial)


def scan_entry(
    parent: int, relative: Path, entries: dict[str, Entry], destination: Path | None
) -> None:
    name = relative.name
    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if S_ISDIR(info.st_mode):
        child = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
        try:
            scan_directory(child, relative, entries, destination)
        finally:
            os.close(child)
    elif S_ISREG(info.st_mode):
        entries[relative.as_posix()] = scan_file(parent, name, destination)
    elif S_ISLNK(info.st_mode):
        target = os.readlink(name, dir_fd=parent)
        entry = Entry.from_stat("link", info, target)
        entries[relative.as_posix()] = entry
        if destination is not None:
            destination.symlink_to(target)
            preserve_metadata(destination, entry)
    else:
        raise ValueError("Cannot back up a prefix containing special files")


def scan_file(parent: int, name: str, destination: Path | None) -> Entry:
    descriptor = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(descriptor)
        if not S_ISREG(info.st_mode):
            raise ValueError("Prefix file changed type during snapshot")
        content = file_digest(stream, "sha256").hexdigest()
        initial = Entry.from_stat("file", info, content)
        if destination is not None:
            stream.seek(0)
            with destination.open("xb") as output:
                shutil.copyfileobj(stream, output)
            preserve_metadata(destination, initial)
        if initial != Entry.from_stat("file", os.fstat(descriptor), content):
            raise ValueError("Prefix file changed during snapshot")
    return initial


def preserve_metadata(path: Path, entry: Entry) -> None:
    if entry.kind != "link":
        path.chmod(entry.mode)
    os.utime(path, ns=(entry.modified, entry.modified), follow_symlinks=False)
