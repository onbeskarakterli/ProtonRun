"""Application defaults persisted independently of per-executable state."""

from pathlib import Path

from protonrun.core.settings import ApplicationSettings
from protonrun.storage.codecs import dump_settings, load_settings
from protonrun.storage.json_store import Document, JsonStore


class Configuration:
    def __init__(self, path: Path) -> None:
        self.store = JsonStore(path)

    def load(self) -> ApplicationSettings:
        return load_settings(self.store.read())

    def save(self, settings: ApplicationSettings) -> None:
        def update(body: Document) -> Document:
            load_settings(body)
            return dump_settings(settings)

        self.store.update(update)

    def migrate(self) -> None:
        self.store.migrate(load_settings)

    def recover(self) -> None:
        self.store.recover(load_settings)
