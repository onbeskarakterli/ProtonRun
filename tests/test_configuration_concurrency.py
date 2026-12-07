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
