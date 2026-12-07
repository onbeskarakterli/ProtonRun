from pathlib import Path

import pytest

from protonrun.storage.locations import Locations


@pytest.mark.parametrize("value", [None, "", "relative", "~/unexpanded", "/bad\0path"])
def test_xdg_fallbacks_are_side_effect_free(tmp_path: Path, value: str | None) -> None:
    keys = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")
    environment = {} if value is None else dict.fromkeys(keys, value)
    roots = Locations.resolve(home=tmp_path, environment=environment)
    assert (
        roots.settings,
        roots.profiles,
        roots.logs,
        roots.recent,
        roots.proton,
        roots.graphics,
        roots.prefixes,
        roots.downloads,
    ) == tuple(
        tmp_path / path
        for path in (
            ".config/protonrun/settings.json",
            ".config/protonrun/profiles.json",
            ".local/state/protonrun/logs",
            ".local/state/protonrun/recent.json",
            ".local/share/protonrun/proton",
            ".local/share/protonrun/graphics",
            ".local/share/protonrun/prefixes",
            ".cache/protonrun/downloads",
        )
    )
    assert not list(tmp_path.iterdir())


def test_xdg_configured_bases_are_independently_applied(tmp_path: Path) -> None:
    roots = Locations.resolve(
        home=tmp_path,
        environment={
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
            "XDG_STATE_HOME": str(tmp_path / "state"),
        },
    )
    assert (roots.config, roots.data, roots.cache, roots.state) == tuple(
        tmp_path / kind / "protonrun" for kind in ("cfg", "data", "cache", "state")
    )
    assert not list(tmp_path.iterdir())
