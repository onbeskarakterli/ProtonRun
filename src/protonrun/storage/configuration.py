"""Application defaults persisted independently of per-executable state."""

from collections.abc import Callable
from pathlib import Path

from protonrun.core.settings import ApplicationSettings
from protonrun.storage.codecs import dump_settings, load_settings
from protonrun.storage.json_store import Document, JsonStore, object_value


def has_graphics(body: Document) -> bool:
    return "graphics" in object_value(body.get("defaults", {}), "defaults")


class Configuration:
    def __init__(self, path: Path) -> None:
        self.store = JsonStore(path, has_graphics=has_graphics)

    def load(self) -> ApplicationSettings:
        return load_settings(self.store.read())

    def save(self, settings: ApplicationSettings) -> None:
        """Intentionally replace the entire settings document."""
        self.update(lambda _current: settings)

    def update(self, transform: Callable[[ApplicationSettings], ApplicationSettings]) -> None:
        """Apply an edit to the latest settings while holding the document lock."""

        def edit(body: Document) -> Document:
            return dump_settings(transform(load_settings(body)))

        self.store.update(edit, load_settings)

    def migrate(self) -> None:
        self.store.migrate(load_settings)

    def recover(self) -> None:
        self.store.recover(load_settings)
