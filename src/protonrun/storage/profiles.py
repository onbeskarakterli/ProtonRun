"""Load and update independent profiles by canonical executable path."""

from collections.abc import Callable
from pathlib import Path

from protonrun.core.executables import Executable
from protonrun.core.settings import Profile
from protonrun.storage.codecs import dump_executable, dump_options, load_executable, load_options
from protonrun.storage.json_store import (
    Document,
    JsonStore,
    StorageError,
    check_fields,
    object_value,
)


def decode_profiles(body: Document) -> dict[Path, Profile]:
    check_fields(body, {"profiles"}, "Profiles")
    entries = object_value(body.get("profiles", {}), "profiles")
    profiles = {}
    for key, raw in entries.items():
        record = object_value(raw, "profile")
        check_fields(record, {"executable", "options"}, "Profile")
        executable = load_executable(record.get("executable"))
        if key != str(executable.path):
            raise StorageError("Profile key differs from executable identity")
        profiles[executable.path] = Profile(executable, load_options(record.get("options")))
    return profiles


def encode_profiles(profiles: dict[Path, Profile]) -> Document:
    return {
        "profiles": {
            str(path): {
                "executable": dump_executable(profile.executable),
                "options": dump_options(profile.options),
            }
            for path, profile in sorted(profiles.items())
        }
    }


def has_graphics(body: Document) -> bool:
    return any(profile.options.graphics.entries for profile in decode_profiles(body).values())


class Profiles:
    def __init__(self, path: Path) -> None:
        self.store = JsonStore(path, has_graphics=has_graphics)

    def load(self, executable: Executable) -> Profile | None:
        return decode_profiles(self.store.read()).get(executable.path)

    def save(self, profile: Profile) -> None:
        """Intentionally replace this executable's complete profile."""
        self.update(profile.executable, lambda _current: profile)

    def update(
        self, executable: Executable, transform: Callable[[Profile | None], Profile]
    ) -> None:
        """Apply an edit to the latest profile while holding the document lock."""

        def edit(body: Document) -> Document:
            profiles = decode_profiles(body)
            profile = transform(profiles.get(executable.path))
            if profile.executable != executable:
                raise StorageError("Updated profile belongs to a different executable")
            profiles[executable.path] = profile
            return encode_profiles(profiles)

        self.store.update(edit, decode_profiles)

    def reset(self, executable: Executable) -> None:
        self.save(Profile(executable))

    def remove(self, executable: Executable) -> None:
        def update(body: Document) -> Document:
            profiles = decode_profiles(body)
            profiles.pop(executable.path, None)
            return encode_profiles(profiles)

        self.store.update(update, decode_profiles)

    def migrate(self) -> None:
        self.store.migrate(decode_profiles)

    def recover(self) -> None:
        self.store.recover(decode_profiles)
