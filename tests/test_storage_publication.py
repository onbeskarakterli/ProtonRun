from pathlib import Path
from typing import cast

import pytest

from protonrun.core.executables import Executable
from protonrun.core.settings import ApplicationSettings, LaunchOptions, LaunchSettings, Profile
from protonrun.storage.configuration import Configuration
from protonrun.storage.json_store import StorageError
from protonrun.storage.profiles import Profiles
from protonrun.storage.recent import Recent


def test_invalid_python_setting_is_not_published(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    store = Configuration(path)
    store.save(ApplicationSettings())
    before = path.read_bytes()
    malformed = ApplicationSettings(LaunchSettings(capture_logs=cast(bool, "private-value")))
    with pytest.raises(StorageError, match="boolean") as error:
        store.save(malformed)
    assert "private-value" not in str(error.value)
    assert path.read_bytes() == before
    assert store.load() == ApplicationSettings()


def test_invalid_python_profile_does_not_replace_valid_record(tmp_path: Path) -> None:
    path = tmp_path / "profiles.json"
    store = Profiles(path)
    executable = Executable.identify(tmp_path / "game.exe")
    store.save(Profile(executable))
    before = path.read_bytes()
    malformed = Profile(executable, LaunchOptions(capture_logs=cast(bool, 1)))
    with pytest.raises(StorageError, match="boolean"):
        store.save(malformed)
    assert path.read_bytes() == before
    assert store.load(executable) == Profile(executable)


def test_invalid_python_history_path_does_not_replace_valid_record(tmp_path: Path) -> None:
    path = tmp_path / "recent.json"
    store = Recent(path)
    healthy = Executable.identify(tmp_path / "good.exe")
    store.record_success(healthy)
    before = path.read_bytes()
    invalid = Executable(tmp_path / "bad.exe", tmp_path / "\udcff")
    with pytest.raises(StorageError, match="invalid Unicode"):
        store.record_success(invalid)
    assert path.read_bytes() == before
    assert store.load() == (healthy,)
