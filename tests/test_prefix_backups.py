import errno
import json
import os
from pathlib import Path

import pytest

from protonrun.core.prefixes import PrefixPaths
from protonrun.prefixes import backup as backups
from protonrun.prefixes.inspection import inspect, state_digest
from protonrun.prefixes.snapshot import Entry, capture


@pytest.fixture
def external_tree(tmp_path: Path) -> Path:
    root = tmp_path / "external"
    root.mkdir()
    folder = root / "files"
    folder.mkdir(mode=0o750)
    file = folder / "data.bin"
    file.write_bytes(b"approved bytes")
    file.chmod(0o640)
    external = tmp_path / "external-target"
    external.write_bytes(b"outside")
    (folder / "link").symlink_to(external)
    return root


def test_backup_matches_content_modes_timestamps_and_links(
    external_tree: Path, tmp_path: Path
) -> None:
    prefix = inspect(PrefixPaths(external_tree))
    before = capture(external_tree)
    output = backups.backup(prefix, tmp_path / "backups", state_digest(prefix))
    manifest = json.loads((output / "manifest.json").read_bytes())
    assert manifest["approved_digest"] == state_digest(prefix)
    assert manifest["entries"]["files/data.bin"]["content"] == before["files/data.bin"].content
    restored = output / "prefix"
    assert (restored / "files/data.bin").read_bytes() == b"approved bytes"
    assert (restored / "files/link").readlink() == tmp_path / "external-target"
    actual = capture(restored)
    assert before.keys() == actual.keys()
    assert all(entry.equivalent(actual[name]) for name, entry in before.items())
    assert capture(external_tree) == before
    assert (tmp_path / "external-target").read_bytes() == b"outside"


@pytest.mark.parametrize("damage", ["bytes", "missing", "mode", "source", "enospc"])
def test_inconsistent_backup_never_publishes(
    external_tree: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    prefix = inspect(PrefixPaths(external_tree))
    approved = state_digest(prefix)
    real_capture = capture

    def change(root: Path, destination: Path | None = None) -> dict[str, Entry]:
        if destination is not None and damage == "enospc":
            destination.mkdir()
            raise OSError(errno.ENOSPC, "fixture disk is full")
        result = real_capture(root, destination)
        if destination is not None:
            alter_backup(root, destination, damage)
        return result

    monkeypatch.setattr(backups, "capture", change)
    output = tmp_path / "backups"
    with pytest.raises(OSError if damage == "enospc" else ValueError):
        backups.backup(prefix, output, approved)
    assert not list(output.iterdir())
    assert (tmp_path / "external-target").read_bytes() == b"outside"


def alter_backup(source: Path, destination: Path, damage: str) -> None:
    copied = destination / "files/data.bin"
    if damage == "bytes":
        copied.write_bytes(b"corrupted copy")
    elif damage == "missing":
        copied.unlink()
    elif damage == "mode":
        copied.chmod(0o600)
    elif damage == "source":
        (source / "files/data.bin").write_bytes(b"changed while copying")


def test_prefix_snapshot_rejects_fifo_without_opening_it(external_tree: Path) -> None:
    os.mkfifo(external_tree / "pipe")
    with pytest.raises(ValueError, match="special files"):
        state_digest(inspect(PrefixPaths(external_tree)))
