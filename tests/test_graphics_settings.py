import json
from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.graphics import GraphicsSettings
from protonrun.core.settings import (
    ApplicationSettings,
    LaunchOptions,
    LaunchRequest,
    LaunchSettings,
    Profile,
)
from protonrun.storage.configuration import Configuration
from protonrun.storage.json_store import StorageError
from protonrun.storage.profiles import Profiles


def test_graphics_storage_and_per_field_precedence(tmp_path: Path) -> None:
    configuration = Configuration(tmp_path / "settings.json")
    configuration.store.path.write_text(
        '{"schema_version":1,"data":{"defaults":{"capture_logs":false}}}'
    )
    legacy = configuration.store.path.read_bytes()
    assert configuration.load().defaults.graphics.entries == ()
    assert configuration.store.path.read_bytes() == legacy
    defaults = GraphicsSettings((("wayland", "on"), ("dxvk_hud", "fps"), ("shader_cache", "off")))
    configuration.save(ApplicationSettings(LaunchSettings(graphics=defaults)))
    assert json.loads(configuration.store.path.read_bytes())["schema_version"] == 2

    app = Executable.identify(tmp_path / "test.exe")
    profiles = Profiles(tmp_path / "profiles.json")
    options = LaunchOptions(graphics=GraphicsSettings((("dxvk_hud", "full"), ("gamemode", "on"))))
    profiles.save(Profile(app, options))
    assert json.loads(profiles.store.path.read_bytes())["schema_version"] == 2
    request = LaunchRequest(app, LaunchOptions(graphics=GraphicsSettings((("wayland", "auto"),))))
    result = request.effective(configuration.load(), profiles.load(app))
    assert dict(result.graphics.entries) == {
        "wayland": "auto",
        "dxvk_hud": "full",
        "shader_cache": "off",
        "gamemode": "on",
    }
    profiles.reset(app)
    assert profiles.load(app) == Profile(app)


@pytest.mark.parametrize(
    "graphics",
    [{"wayland": True}, {"wined3d": "invented"}, {"gpu": "0"}, {"dxvk_fps": "-1"}, {"fake": "on"}],
)
def test_invalid_graphics_documents_are_rejected(
    tmp_path: Path, graphics: dict[str, object]
) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"schema_version": 2, "data": {"defaults": {"graphics": graphics}}}))
    with pytest.raises(StorageError):
        Configuration(path).load()
