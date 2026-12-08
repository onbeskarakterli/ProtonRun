import os
from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, Environment, LaunchSettings
from protonrun.launch import direct, umu
from protonrun.proton.discovery import validate_installation


def test_umu_command_keeps_arguments_and_overrides_without_inheriting_runtime_paths(
    tmp_path: Path, proton_tree: Path
) -> None:
    umu_run = tmp_path / "umu-run"
    umu_run.touch(mode=0o700)
    game = Executable.identify(tmp_path / "game with spaces.exe")
    paths = PrefixPaths(tmp_path / "compat", tmp_path / "compat/pfx")
    settings = LaunchSettings(
        arguments=("two words", "", ";$literal"),
        working_directory=tmp_path / "cwd",
        environment=Environment((("TEST", "two words"),)),
    )
    command = umu.plan(
        game,
        settings,
        validate_installation(proton_tree),
        paths,
        {
            "PATH": str(tmp_path),
            "TEST": "inherited",
            "WINEPREFIX": "/unrelated",
            "UMU_NO_PROTON": "1",
            "PROTONPATH": "/old",
            "HOME": str(tmp_path),
        },
    )
    assert command.arguments == (str(umu_run), str(game.path), "two words", "", ";$literal")
    assert command.directory == settings.working_directory
    assert command.environment["WINEPREFIX"] == str(paths.compatibility_root)
    assert command.environment["PROTONPATH"] == str(proton_tree)
    assert command.environment["TEST"] == "two words"
    assert "UMU_NO_PROTON" not in command.environment


def test_missing_umu_is_actionable(tmp_path: Path, proton_tree: Path) -> None:
    with pytest.raises(ValueError, match="umu-run is unavailable"):
        umu.plan(
            Executable.identify(tmp_path / "game"),
            LaunchSettings(),
            validate_installation(proton_tree),
            PrefixPaths(tmp_path),
            {"PATH": str(tmp_path)},
        )


def test_direct_requires_existing_client_and_maps_data_root(
    tmp_path: Path, proton_tree: Path
) -> None:
    exe = Executable.identify(tmp_path / "app.exe")
    settings = LaunchSettings(backend=Backend.DIRECT, arguments=("a b", ""))
    install = validate_installation(proton_tree)
    paths = PrefixPaths(tmp_path / "compat", tmp_path / "compat/pfx")
    with pytest.raises(ValueError, match="real Steam client"):
        direct.plan(exe, settings, install, paths, {"PATH": os.defpath}, None)
    client = tmp_path / "steam"
    client.mkdir()
    (client / "steam.sh").touch()
    plan = direct.plan(exe, settings, install, paths, {"PATH": os.defpath}, client)
    assert plan.arguments == (
        str(install.executable),
        "waitforexitandrun",
        str(exe.path),
        "a b",
        "",
    )
    assert plan.environment["STEAM_COMPAT_CLIENT_INSTALL_PATH"] == str(client)
    assert plan.environment["STEAM_COMPAT_DATA_PATH"] == str(paths.compatibility_root)
    assert plan.directory == exe.path.parent
    assert "WINEPREFIX" not in plan.environment
    with pytest.raises(ValueError, match="real Steam client|python3"):
        direct.plan(exe, settings, install, paths, {"PATH": str(tmp_path)}, client)
    with pytest.raises(ValueError, match="nested"):
        direct.plan(
            exe, settings, install, PrefixPaths(tmp_path, tmp_path), {"PATH": os.defpath}, client
        )


def test_protected_variables_rejected_without_leaking_value(
    tmp_path: Path, proton_tree: Path
) -> None:
    launcher = tmp_path / "umu-run"
    launcher.touch(mode=0o700)
    settings = LaunchSettings(environment=Environment((("PROTONPATH", "literal secret"),)))
    with pytest.raises(ValueError, match="PROTONPATH") as error:
        umu.plan(
            Executable.identify(tmp_path / "game"),
            settings,
            validate_installation(proton_tree),
            PrefixPaths(tmp_path),
            {"PATH": str(tmp_path)},
        )
    assert "literal secret" not in str(error.value)


def test_validated_graphics_keys_are_separate_from_host_and_user_settings() -> None:
    from protonrun.launch.environment import compose

    output = compose(
        {"DXVK_HUD": "old", "PROTON_ENABLE_WAYLAND": "old", "WINEPREFIX": "old"},
        Environment((("LIBGL_DEBUG", "verbose"),)),
        {"WINEPREFIX": "/approved"},
        graphics=Environment((("DXVK_HUD", "fps"), ("PROTON_ENABLE_WAYLAND", "1"))),
    )
    assert output == {
        "DXVK_HUD": "fps",
        "PROTON_ENABLE_WAYLAND": "1",
        "LIBGL_DEBUG": "verbose",
        "WINEPREFIX": "/approved",
    }


@pytest.mark.parametrize(
    "name",
    ["WINEPREFIX", "PROTONPATH", "STEAM_COMPAT_DATA_PATH", "UMU_NO_RUNTIME", "PROTON_USE_WOW64"],
)
def test_graphics_boundary_rejects_runtime_or_prefix_overrides(name: str) -> None:
    from protonrun.launch.environment import compose

    with pytest.raises(ValueError, match="not permitted"):
        compose({}, Environment(), {}, graphics=Environment(((name, "forbidden"),)))


def test_graphics_cannot_override_user_choice_or_backend_owned_value() -> None:
    from protonrun.launch.environment import compose

    graphics = Environment((("DXVK_HUD", "fps"),))
    with pytest.raises(ValueError, match="conflicts"):
        compose({}, Environment((("DXVK_HUD", "devinfo"),)), {}, graphics=graphics)
    with pytest.raises(ValueError, match="not permitted"):
        compose({}, Environment(), {"DXVK_HUD": "backend"}, graphics=graphics)


def test_direct_ge_protonfixes_uses_no_app_sentinel_for_digitless_root(
    tmp_path: Path, ge_proton_11_17: Path
) -> None:
    (tmp_path / "steam.sh").touch()
    install = validate_installation(ge_proton_11_17)
    for root, expected in ((Path("/compat"), "0"), (Path("/compat/0"), None)):
        command = direct.plan(
            Executable.identify(tmp_path / "app.exe"),
            LaunchSettings(backend=Backend.DIRECT),
            install,
            PrefixPaths(root, root / "pfx"),
            {"PATH": os.defpath, "SteamAppId": "1234"},
            tmp_path,
        )
        assert command.environment["STEAM_COMPAT_DATA_PATH"] == str(root)
        assert command.environment.get("SteamAppId") == expected
        assert "PROTONFIXES_DISABLE" not in command.environment
