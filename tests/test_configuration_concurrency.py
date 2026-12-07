from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from protonrun.core.settings import ApplicationSettings, Environment, LaunchSettings
from protonrun.storage.configuration import Configuration


def write_configuration(path: Path, revision: str) -> None:
    settings = LaunchSettings(
        arguments=(revision,) * 30,
        environment=Environment((("REVISION", revision),)),
    )
    Configuration(path).save(ApplicationSettings(settings))


def test_concurrent_configuration_reads_only_see_complete_revisions(tmp_path: Path) -> None:
    path = tmp_path / "config" / "settings.json"
    revisions = tuple(str(number) for number in range(16))
    write_configuration(path, revisions[0])
    config = Configuration(path)
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(write_configuration, path, revision) for revision in revisions]
        for future in futures:
            future.result(timeout=15)
            defaults = config.load().defaults
            revision = dict(defaults.environment.entries)["REVISION"]
            assert revision in revisions
            assert defaults.arguments == (revision,) * 30


def test_configuration_edits_use_latest_snapshot(tmp_path: Path) -> None:
    from dataclasses import replace

    from protonrun.core.settings import Backend

    path = tmp_path / "settings.json"
    first, second = Configuration(path), Configuration(path)
    original = first.load()
    assert second.load() == original
    first.update(
        lambda current: replace(current, defaults=replace(current.defaults, capture_logs=False))
    )
    second.update(
        lambda current: replace(current, defaults=replace(current.defaults, backend=Backend.DIRECT))
    )
    assert first.load().defaults == LaunchSettings(backend=Backend.DIRECT, capture_logs=False)
    first.save(original)
    assert second.load() == original


def test_configuration_edit_can_reject_conflicting_user_choice(tmp_path: Path) -> None:
    from dataclasses import replace

    import pytest

    from protonrun.core.settings import Backend

    path = tmp_path / "settings.json"
    first, second = Configuration(path), Configuration(path)
    original = first.load()
    second.update(
        lambda current: replace(current, defaults=replace(current.defaults, backend=Backend.DIRECT))
    )

    def edit(current: ApplicationSettings) -> ApplicationSettings:
        if current.defaults.backend != original.defaults.backend:
            raise ValueError("The launch backend changed while editing")
        return replace(current, defaults=replace(current.defaults, backend=Backend.UMU))

    with pytest.raises(ValueError, match="changed while editing"):
        first.update(edit)
    assert first.load().defaults.backend == Backend.DIRECT
