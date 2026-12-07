"""Resolve ProtonRun locations according to the XDG base directory rules."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from os.path import normpath
from pathlib import Path

from protonrun.core.executables import validate_absolute


def base_directory(environment: Mapping[str, str], key: str, fallback: Path) -> Path:
    raw = environment.get(key, "")
    if raw.startswith("/") and "\0" not in raw:
        return Path(normpath(raw))
    return fallback


@dataclass(frozen=True)
class Locations:
    config: Path
    data: Path
    cache: Path
    state: Path

    @classmethod
    def resolve(
        cls, *, home: Path | None = None, environment: Mapping[str, str] | None = None
    ) -> "Locations":
        home = Path.home() if home is None else home
        validate_absolute(home)
        values = os.environ if environment is None else environment
        return cls(
            config=base_directory(values, "XDG_CONFIG_HOME", home / ".config") / "protonrun",
            data=base_directory(values, "XDG_DATA_HOME", home / ".local/share") / "protonrun",
            cache=base_directory(values, "XDG_CACHE_HOME", home / ".cache") / "protonrun",
            state=base_directory(values, "XDG_STATE_HOME", home / ".local/state") / "protonrun",
        )

    @property
    def settings(self) -> Path:
        return self.config / "settings.json"

    @property
    def profiles(self) -> Path:
        return self.config / "profiles.json"

    @property
    def recent(self) -> Path:
        return self.state / "recent.json"

    @property
    def logs(self) -> Path:
        return self.state / "logs"

    @property
    def proton(self) -> Path:
        return self.data / "proton"

    @property
    def graphics(self) -> Path:
        return self.data / "graphics"

    @property
    def prefixes(self) -> Path:
        return self.data / "prefixes"

    @property
    def downloads(self) -> Path:
        return self.cache / "downloads"
