import json
import os
import sys
from pathlib import Path

import pytest

from protonrun.cli import main
from protonrun.core.executables import Executable
from protonrun.core.settings import ApplicationSettings, Environment, LaunchOptions, Profile
from protonrun.storage.configuration import Configuration
from protonrun.storage.locations import Locations
from protonrun.storage.profiles import Profiles
from protonrun.storage.recent import Recent

FIXTURE = """
import json, os, sys
from pathlib import Path
root = Path(os.environ.get("WINEPREFIX") or os.environ["STEAM_COMPAT_DATA_PATH"])
wine = root / "pfx"
(wine / "drive_c").mkdir(parents=True, exist_ok=True)
(wine / "system.reg").touch()
(root / "version").write_text("11.0-100\\n")
print(json.dumps({"args": sys.argv[1:], "directory": os.getcwd(), "token": os.getenv("MY_TOKEN")}))
sys.exit(int(os.environ.get("TEST_EXIT", "0")))
"""


@pytest.fixture
def local_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Locations:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(home / name.lower()))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.defpath)
    return Locations.resolve()


def entry(monkeypatch: pytest.MonkeyPatch, arguments: list[str]) -> int:
    monkeypatch.setattr("sys.argv", ["protonrun", *arguments])
    with pytest.raises(SystemExit) as exit_info:
        main()
    return int(str(exit_info.value.code))


def write_umu(tmp_path: Path) -> Path:
    launcher = tmp_path / "umu-run"
    launcher.write_text(f"#!{sys.executable}\n" + FIXTURE)
    launcher.chmod(0o700)
    return launcher


def test_umu_workflow_uses_saved_profile_and_sanitized_logs(
    local_host: Locations,
    tmp_path: Path,
    ge_proton_11_17: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_umu(tmp_path)
    game = tmp_path / "game space.exe"
    game.touch()
    executable = Executable.identify(game)
    Profiles(local_host.profiles).save(
        Profile(
            executable,
            LaunchOptions(
                working_directory=tmp_path,
                environment=Environment((("MY_TOKEN", "private token"),)),
                arguments=("preset",),
            ),
        )
    )
    Configuration(local_host.settings).save(
        ApplicationSettings(proton_search_paths=(ge_proton_11_17.parent,))
    )
    args = ["launch", "--raw-log", str(game), "--", "passed with spaces", "", ";"]
    assert entry(monkeypatch, args) == 0
    (diagnostic,) = local_host.logs.glob("*.json")
    assert "private token" not in diagnostic.read_text()
    assert "passed with spaces" not in diagnostic.read_text()
    raw = json.loads(diagnostic.with_suffix(".raw").read_bytes())
    assert raw == {
        "args": [str(game), "passed with spaces", "", ";"],
        "directory": str(tmp_path),
        "token": "private token",
    }
    assert diagnostic.stat().st_mode & 0o777 == 0o600
    assert Recent(local_host.recent).load() == (executable,)
    assert not list((local_host.state / "prefix-records").glob("*.busy"))


def test_direct_workflow_propagates_exit_without_recording_success(
    local_host: Locations,
    tmp_path: Path,
    proton_tree: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = proton_tree / "proton"
    script.write_text(script.read_text() + FIXTURE)
    steam = tmp_path / "client"
    steam.mkdir()
    (steam / "steam.sh").touch()
    game = tmp_path / "direct.exe"
    game.touch()
    args = [
        "launch",
        "--backend",
        "direct",
        "--steam-client",
        str(steam),
        "--proton",
        str(proton_tree),
        "--env",
        "TEST_EXIT=7",
        str(game),
        "literal",
    ]
    assert entry(monkeypatch, args) == 7
    assert Recent(local_host.recent).load() == ()
    (diagnostic,) = local_host.logs.glob("*.json")
    record = json.loads(diagnostic.read_bytes())
    assert record["exit_code"] == 7
    assert record["backend"] == "direct"
    assert not list(local_host.logs.glob("*.raw"))
    assert not list((local_host.state / "prefix-records").glob("*.busy"))


def test_inspection_does_not_create_new_prefix_or_runtime_state(
    local_host: Locations,
    tmp_path: Path,
    ge_proton_11_17: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    game = tmp_path / "inspect.exe"
    game.touch()
    args = ["launch", "--inspect", "--proton", str(ge_proton_11_17), "--isolated", str(game)]
    assert entry(monkeypatch, args) == 0
    assert "Prefix layout: missing; ownership: unverified" in capsys.readouterr().out
    assert not local_host.state.exists()
    assert not local_host.prefixes.exists()


def test_cli_rejects_missing_pin_before_creating_prefixes(
    local_host: Locations,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    game = tmp_path / "game.exe"
    game.touch()
    assert entry(monkeypatch, ["launch", "--proton", str(tmp_path / "unknown"), str(game)]) == 1
    assert "Selected Proton installation is unavailable" in capsys.readouterr().err
    assert not local_host.prefixes.exists()


def test_development_help_preserves_version_entry_point(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert entry(monkeypatch, ["--help"]) == 0
    assert "Development launch" in capsys.readouterr().out
    assert entry(monkeypatch, ["launch", "--help"]) == 0
    assert "--inspect" in capsys.readouterr().out
