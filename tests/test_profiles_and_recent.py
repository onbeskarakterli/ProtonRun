import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.prefixes import PrefixMode, PrefixOwner, PrefixPaths, PrefixPolicy
from protonrun.core.settings import (
    ApplicationSettings,
    Backend,
    Environment,
    LaunchOptions,
    LaunchRequest,
    Profile,
    ProtonSelection,
)
from protonrun.storage.json_store import StorageError
from protonrun.storage.locations import Locations
from protonrun.storage.profiles import Profiles
from protonrun.storage.recent import RECENT_LIMIT, Recent


def test_profile_round_trip_preserves_selected_settings_and_leaves_history_empty(
    tmp_path: Path,
) -> None:
    game = tmp_path / "game.exe"
    game.touch()
    external = tmp_path / "existing-prefix"
    external.mkdir()
    paths = Locations.resolve(home=tmp_path, environment={})
    profiles = Profiles(paths.profiles)
    recent = Recent(paths.recent)
    executable = Executable.identify(game)
    chosen = ProtonSelection("pinned-and-currently-unavailable")
    policy = PrefixPolicy(
        PrefixMode.CUSTOM, PrefixOwner.EXTERNAL, PrefixPaths(wine_prefix=external)
    )
    profile = Profile(
        executable,
        LaunchOptions(
            backend=Backend.DIRECT,
            proton=chosen,
            prefix=policy,
            arguments=("two words", ""),
            working_directory=None,
            environment=Environment((("EMPTY", ""),)),
            capture_logs=False,
        ),
    )
    assert profiles.load(executable) is None
    profiles.save(profile)
    loaded = Profiles(paths.profiles).load(executable)
    assert loaded == profile
    effective = LaunchRequest(executable).effective(ApplicationSettings(), loaded)
    assert (effective.proton, effective.prefix.paths.wine_prefix) == (chosen, external)
    assert effective.proton.unavailable({"different-version"})
    assert not effective.proton.unavailable({"pinned-and-currently-unavailable"})
    assert not paths.prefixes.exists()
    assert recent.load() == ()
    assert not paths.state.exists()


def test_profile_update_reset_and_removal_preserve_user_data(tmp_path: Path) -> None:
    game = tmp_path / "game.exe"
    game.write_bytes(b"game")
    external = tmp_path / "existing-prefix"
    external.mkdir()
    save = external / "saved-game"
    save.write_bytes(b"saved game")
    executable = Executable.identify(game)
    profiles = Profiles(tmp_path / "profiles.json")
    policy = PrefixPolicy(
        PrefixMode.CUSTOM, PrefixOwner.EXTERNAL, PrefixPaths(wine_prefix=external)
    )
    profiles.save(Profile(executable, LaunchOptions(prefix=policy)))
    profiles.save(Profile(executable, LaunchOptions(arguments=("changed",))))
    assert profiles.load(executable) == Profile(executable, LaunchOptions(arguments=("changed",)))
    profiles.reset(executable)
    assert profiles.load(executable) == Profile(executable)
    assert (
        LaunchRequest(executable).effective(ApplicationSettings(), profiles.load(executable))
        == ApplicationSettings().defaults
    )
    profiles.remove(executable)
    assert profiles.load(executable) is None
    assert game.read_bytes() == b"game"
    assert save.read_bytes() == b"saved game"


def test_profile_alias_and_missing_executable(tmp_path: Path) -> None:
    game = tmp_path / "game.exe"
    game.touch()
    alias = tmp_path / "alias.exe"
    alias.symlink_to(game)
    executable = Executable.identify(alias)
    profiles = Profiles(tmp_path / "profiles.json")
    profiles.save(Profile(executable))
    loaded = profiles.load(Executable.identify(game))
    assert loaded is not None
    assert loaded.executable.selected_path == alias
    game.rename(tmp_path / "relocated.exe")
    assert loaded.executable.missing
    assert profiles.load(executable) == loaded
    assert profiles.load(Executable.identify(tmp_path / "relocated.exe")) is None


def write_profile(path: Path, game: Path) -> None:
    Profiles(path).save(Profile(Executable.identify(game)))


def test_concurrent_processes_do_not_lose_profile_updates(tmp_path: Path) -> None:
    path = tmp_path / "profiles.json"
    games = [tmp_path / f"game-{number}.exe" for number in range(24)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(write_profile, path, game) for game in games]
        for future in futures:
            future.result(timeout=15)
            assert isinstance(json.loads(path.read_bytes())["data"]["profiles"], dict)
    profiles = Profiles(path)
    assert all(profiles.load(Executable.identify(game)) is not None for game in games)


def test_recent_retention_order_deduplication_and_removal(tmp_path: Path) -> None:
    recent = Recent(tmp_path / "state" / "recent.json")
    games = tuple(Executable.identify(tmp_path / f"game-{i}.exe") for i in range(RECENT_LIMIT + 3))
    for game in games:
        recent.record_success(game)
    assert recent.load() == games[-RECENT_LIMIT:][::-1]
    recent.record_success(games[-3])
    assert recent.load()[0] == games[-3]
    assert len(set(recent.load())) == RECENT_LIMIT
    assert recent.load()[0].missing
    recent.remove(games[-3])
    assert games[-3] not in recent.load()
    recent.clear()
    assert recent.load() == ()


def test_history_rejects_duplicate_records_without_silent_repair(tmp_path: Path) -> None:
    path = tmp_path / "recent.json"
    game = str(tmp_path / "game.exe")
    entry = {"path": game, "selected_path": game}
    path.write_text(json.dumps({"schema_version": 1, "data": {"entries": [entry, entry]}}))
    path.chmod(0o600)
    recent = Recent(path)
    with pytest.raises(StorageError, match="Duplicate executable"):
        recent.clear()
    with pytest.raises(StorageError, match="Duplicate executable"):
        recent.load()


@pytest.mark.parametrize("kind", [Profiles, Recent])
def test_collection_documents_migrate_and_recover(
    tmp_path: Path, kind: type[Profiles] | type[Recent]
) -> None:
    path = tmp_path / "collection.json"
    legacy = b'{"schema_version":0}'
    path.write_bytes(legacy)
    path.chmod(0o600)
    collection = kind(path)
    collection.migrate()
    assert json.loads(path.read_bytes())["schema_version"] == 1
    assert (tmp_path / "collection.json.v0.bak").read_bytes() == legacy
    path.unlink()
    collection.recover()
    assert json.loads(path.read_bytes()) == {"schema_version": 1, "data": {}}


def test_profile_identity_mismatch_does_not_replace_record(tmp_path: Path) -> None:
    path = tmp_path / "profiles.json"
    game = str(tmp_path / "game.exe")
    data = {
        "profiles": {
            "wrong-key": {"executable": {"path": game, "selected_path": game}, "options": {}}
        }
    }
    path.write_text(json.dumps({"schema_version": 1, "data": data}))
    path.chmod(0o600)
    profiles = Profiles(path)
    executable = Executable.identify(Path(game))
    with pytest.raises(StorageError, match="identity"):
        profiles.remove(executable)
    assert json.loads(path.read_bytes())["data"] == data


def test_profile_edits_use_latest_record_and_cannot_change_identity(tmp_path: Path) -> None:
    from dataclasses import replace

    path = tmp_path / "profiles.json"
    game = Executable.identify(tmp_path / "game.exe")
    other = Executable.identify(tmp_path / "other.exe")
    first, second = Profiles(path), Profiles(path)
    first.save(Profile(game))
    assert first.load(game) == second.load(game)

    def set_arguments(current: Profile | None) -> Profile:
        assert current is not None
        return replace(current, options=replace(current.options, arguments=("new",)))

    def set_backend(current: Profile | None) -> Profile:
        assert current is not None
        return replace(current, options=replace(current.options, backend=Backend.DIRECT))

    first.update(game, set_arguments)
    second.update(game, set_backend)
    expected = Profile(game, LaunchOptions(arguments=("new",), backend=Backend.DIRECT))
    assert first.load(game) == expected
    with pytest.raises(StorageError, match="different executable"):
        first.update(game, lambda _current: Profile(other))
    assert second.load(game) == expected
