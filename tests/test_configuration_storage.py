import json
from pathlib import Path
from stat import S_IMODE

import pytest

from protonrun.core.settings import ApplicationSettings, Environment, LaunchSettings
from protonrun.storage.configuration import Configuration
from protonrun.storage.json_store import StorageError, UnsupportedSchema


def test_private_utf8_configuration_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "config" / "settings.json"
    storage = Configuration(path)
    assert storage.load() == ApplicationSettings()
    assert not path.parent.exists()
    settings = ApplicationSettings(
        LaunchSettings(
            arguments=("two words", "", "游戏"),
            working_directory=tmp_path,
            environment=Environment((("EMPTY", ""), ("KEY", "sëcret"))),
            capture_logs=False,
        )
    )
    storage.save(settings)
    assert Configuration(path).load() == settings
    assert "游戏".encode() in path.read_bytes()
    assert json.loads(path.read_bytes())["schema_version"] == 1
    assert S_IMODE(path.stat().st_mode) == 0o600
    assert S_IMODE(path.parent.stat().st_mode) == 0o700
    assert S_IMODE(path.with_suffix(".json.lock").stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b'{"schema_version":true,"data":{}}', "must be an integer"),
        (b'{"schema_version":1,"data":{},"other":1}', "unexpected fields"),
        (b'{"schema_version":1,"data":null}', "must be an object"),
        (b'{"schema_version":1,"data":{"other":1}}', "unexpected fields"),
        (b'{"schema_version":1,"data":{"defaults":{"unexpected":1}}}', "unexpected fields"),
        (b'{"schema_version":1,"data":{"defaults":{"backend":"bad"}}}', "backend"),
        (b'{"schema_version":1,"data":{"defaults":{"arguments":"bad"}}}', "list"),
        (b'{"schema_version":1,"data":{"defaults":{"arguments":[null]}}}', "launch argument"),
        (b'{"schema_version":1,"data":{"defaults":{"capture_logs":1}}}', "boolean"),
        (b'{"schema_version":1,"data":{"defaults":{"environment":{"BAD=VAR":"secret"}}}}', "name"),
        (b'{"schema_version":1,"data":{"defaults":{"environment":{"A":3}}}}', "environment value"),
        (b'{"schema_version":1,"data":{"defaults":{"proton_version":""}}}', "nonempty"),
        (b'{"schema_version":1,"data":{"defaults":{"working_directory":"relative"}}}', "absolute"),
        (b'{"schema_version":1,"data":{"defaults":{"prefix":{"mode":"mistake"}}}}', "prefix"),
        (
            b'{"schema_version":1,"data":{"defaults":{"environment":{"A":"x","A":"secret"}}}}',
            "Duplicate",
        ),
        (b'{"schema_version":1,"data":{"defaults":{"environment":{"A":"\\ud800"}}}}', "Unicode"),
        (b'{"schema_version":1,"data":{"defaults":{"capture_logs":NaN}}}', "Non-finite"),
        (b'{"schema_version":1,"data":{"defaults":"secret"', "Malformed JSON at line"),
        (b"\xff", "UTF-8"),
    ],
)
def test_invalid_config_cannot_be_loaded_or_overwritten(
    tmp_path: Path, payload: bytes, message: str
) -> None:
    destination = tmp_path / "settings.json"
    destination.write_bytes(payload)
    destination.chmod(0o600)
    config = Configuration(destination)
    with pytest.raises(ValueError, match=message) as error:
        config.load()
    assert "secret" not in str(error.value)
    with pytest.raises(ValueError, match=message):
        config.save(ApplicationSettings())
    assert destination.read_bytes() == payload


def test_future_schema_cannot_be_replaced_or_recovered(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    raw = b'{"schema_version":42,"data":{}}'
    path.write_bytes(raw)
    path.chmod(0o600)
    config = Configuration(path)
    with pytest.raises(UnsupportedSchema, match="42"):
        config.load()
    with pytest.raises(UnsupportedSchema):
        config.save(ApplicationSettings())
    with pytest.raises(UnsupportedSchema):
        config.recover()
    assert path.read_bytes() == raw


def test_failed_atomic_replace_preserves_previous_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    config = Configuration(path)
    config.save(ApplicationSettings())
    before = path.read_bytes()

    def fail(_source: Path, _destination: Path) -> None:
        raise OSError("replacement failed")

    with monkeypatch.context() as patch:
        patch.setattr("protonrun.infrastructure.files.os.replace", fail)
        with pytest.raises(OSError, match="replacement failed"):
            config.save(ApplicationSettings(LaunchSettings(capture_logs=False)))
    assert path.read_bytes() == before
    assert not list(tmp_path.glob(".settings.json.*"))
    config.save(ApplicationSettings(LaunchSettings(capture_logs=False)))
    assert not config.load().defaults.capture_logs


def test_directory_sync_failure_reports_visible_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    config = Configuration(path)

    def fail(_directory: Path) -> None:
        raise OSError("sync failed")

    monkeypatch.setattr("protonrun.infrastructure.files.sync_directory", fail)
    with pytest.raises(OSError, match="Replacement published"):
        config.save(ApplicationSettings(LaunchSettings(capture_logs=False)))
    assert not config.load().defaults.capture_logs


def test_migration_with_recovery_keeps_legacy_and_damaged_copies(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    backup = tmp_path / "settings.json.v0.bak"
    legacy = b'{"schema_version":0,"defaults":{"capture_logs":false}}'
    path.write_bytes(legacy)
    path.chmod(0o600)
    config = Configuration(path)
    assert not config.load().defaults.capture_logs
    assert not backup.exists()
    config.migrate()
    assert backup.read_bytes() == legacy
    assert S_IMODE(backup.stat().st_mode) == 0o600
    assert json.loads(path.read_bytes())["schema_version"] == 1
    with pytest.raises(StorageError, match="document is valid"):
        config.recover()
    path.write_bytes(b"damaged")
    path.chmod(0o600)
    config.recover()
    assert not config.load().defaults.capture_logs
    assert (tmp_path / "settings.json.damaged").read_bytes() == b"damaged"
    assert backup.read_bytes() == legacy


def test_migration_does_not_overwrite_conflicting_backup(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    legacy = b'{"schema_version":0}'
    path.write_bytes(legacy)
    path.chmod(0o600)
    backup = tmp_path / "settings.json.v0.bak"
    backup.write_bytes(b"other")
    backup.chmod(0o600)
    with pytest.raises(StorageError, match="different contents"):
        Configuration(path).migrate()
    assert path.read_bytes() == legacy
    assert backup.read_bytes() == b"other"


def test_failed_migration_can_retry_with_preserved_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from protonrun.infrastructure.files import replace_file

    path = tmp_path / "settings.json"
    legacy = b'{"schema_version":0}'
    path.write_bytes(legacy)
    path.chmod(0o600)
    config = Configuration(path)

    def fail_primary(file: Path, data: bytes) -> None:
        if file == path:
            raise OSError("publishing migration failed")
        replace_file(file, data)

    with monkeypatch.context() as patch:
        patch.setattr("protonrun.storage.json_store.replace_file", fail_primary)
        with pytest.raises(OSError, match="publishing migration failed"):
            config.migrate()
    assert path.read_bytes() == legacy
    assert (tmp_path / "settings.json.v0.bak").read_bytes() == legacy
    config.migrate()
    assert json.loads(path.read_bytes())["schema_version"] == 1


@pytest.mark.parametrize("filename", ["settings.json", "settings.json.lock"])
def test_storage_will_not_follow_final_symlink(tmp_path: Path, filename: str) -> None:
    external = tmp_path / "external"
    external.write_bytes(b"outside")
    link = tmp_path / filename
    link.symlink_to(external)
    with pytest.raises(OSError):
        Configuration(tmp_path / "settings.json").save(ApplicationSettings())
    assert link.is_symlink()
    assert external.read_bytes() == b"outside"


def test_recovery_requires_valid_legacy_backup_and_keeps_damaged_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    backup = tmp_path / "settings.json.v0.bak"
    path.write_bytes(b"damaged")
    path.chmod(0o600)
    config = Configuration(path)
    with pytest.raises(StorageError, match="backup is missing"):
        config.recover()
    backup.write_bytes(b'{"schema_version":1,"data":{}}')
    backup.chmod(0o600)
    with pytest.raises(StorageError, match="legacy schema"):
        config.recover()
    backup.write_bytes(b'{"schema_version":0,"defaults":{"arguments":123}}')
    backup.chmod(0o600)
    with pytest.raises(StorageError, match="list"):
        config.recover()
    assert path.read_bytes() == b"damaged"


def test_recovery_preserves_conflicting_damaged_copy(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(b"damaged")
    path.chmod(0o600)
    backup = tmp_path / "settings.json.v0.bak"
    backup.write_bytes(b'{"schema_version":0}')
    backup.chmod(0o600)
    preserved = tmp_path / "settings.json.damaged"
    preserved.write_bytes(b"previous")
    preserved.chmod(0o600)
    with pytest.raises(StorageError, match="Recovery copy already exists"):
        Configuration(path).recover()
    assert path.read_bytes() == b"damaged"
    assert preserved.read_bytes() == b"previous"


def test_nonregular_storage_file_is_rejected_without_blocking(tmp_path: Path) -> None:
    import os

    path = tmp_path / "settings.json"
    os.mkfifo(path)
    with pytest.raises(OSError, match="regular file"):
        Configuration(path).load()
