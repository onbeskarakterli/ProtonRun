from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.settings import ApplicationSettings, Profile
from protonrun.infrastructure.files import UnsafeStorage
from protonrun.storage.configuration import Configuration
from protonrun.storage.profiles import Profiles
from protonrun.storage.recent import Recent


@pytest.mark.parametrize("filename", ["settings.json", "profiles.json", "recent.json"])
def test_public_documents_are_rejected_without_repair(tmp_path: Path, filename: str) -> None:
    path = tmp_path / filename
    raw = b'{"schema_version":1,"data":{}}'
    path.write_bytes(raw)
    path.chmod(0o644)
    executable = Executable.identify(tmp_path / "game.exe")
    operations = {
        "settings.json": (
            Configuration(path).load,
            lambda: Configuration(path).save(ApplicationSettings()),
        ),
        "profiles.json": (
            lambda: Profiles(path).load(executable),
            lambda: Profiles(path).save(Profile(executable)),
        ),
        "recent.json": (Recent(path).load, lambda: Recent(path).record_success(executable)),
    }
    for operation in operations[filename]:
        with pytest.raises(UnsafeStorage, match="permissions"):
            operation()
    assert path.read_bytes() == raw
    assert path.stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize("suffix", [".lock", ".v0.bak", ".damaged"])
def test_public_auxiliary_files_are_never_overwritten(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / "settings.json"
    backup = path.with_name(path.name + ".v0.bak")
    unsafe = path.with_name(path.name + suffix)
    backup.write_bytes(b'{"schema_version":0}')
    backup.chmod(0o600)
    unsafe.touch()
    unsafe.chmod(0o660)
    path.write_bytes(b"damaged")
    path.chmod(0o600)
    before = unsafe.read_bytes()
    with pytest.raises(UnsafeStorage, match="permissions"):
        Configuration(path).recover()
    assert unsafe.read_bytes() == before
    assert unsafe.stat().st_mode & 0o777 == 0o660
    assert path.read_bytes() == b"damaged"


def test_storage_rejects_unowned_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "settings.json"
    config = Configuration(path)
    config.save(ApplicationSettings())
    owner = path.stat().st_uid
    metadata = tmp_path.stat()
    from types import SimpleNamespace

    monkeypatch.setattr("protonrun.infrastructure.files.os.geteuid", lambda: owner + 1)
    original_lstat = Path.lstat

    def fake_lstat(candidate: Path) -> object:
        if candidate == tmp_path:
            return SimpleNamespace(st_mode=metadata.st_mode, st_uid=owner + 1)
        return original_lstat(candidate)

    monkeypatch.setattr(Path, "lstat", fake_lstat)
    with pytest.raises(UnsafeStorage, match="effective user"):
        config.load()


@pytest.mark.parametrize("kind", ["writable", "symlink"])
def test_storage_requires_a_trusted_direct_parent(tmp_path: Path, kind: str) -> None:
    parent = tmp_path / "storage"
    if kind == "writable":
        parent.mkdir(mode=0o700)
        parent.chmod(0o770)
    else:
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        parent.symlink_to(elsewhere, target_is_directory=True)
    configuration = Configuration(parent / "settings.json")
    with pytest.raises(UnsafeStorage):
        configuration.load()
    with pytest.raises(UnsafeStorage):
        configuration.save(ApplicationSettings())
    assert not list(parent.iterdir())
