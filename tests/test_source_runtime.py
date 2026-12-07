import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    root = tmp_path / "source checkout"
    root.mkdir()
    shutil.copyfile(ROOT / "pyproject.toml", root / "pyproject.toml")
    shutil.copytree(ROOT / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__"))
    return root


def source_environment(checkout: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    env["PYTHONPATH"] = str(checkout / "src")
    return env


def test_source_cli_reads_canonical_metadata_without_site_packages(checkout: Path) -> None:
    with (checkout / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    command = [sys.executable, "-S", "-m", "protonrun.cli"]
    for option, expected in (("--version", project["version"]), ("--help", project["description"])):
        result = subprocess.run(
            [*command, option],
            cwd=checkout,
            env=source_environment(checkout),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        assert expected in result.stdout


def test_source_cli_launches_through_isolated_supervisor(
    checkout: Path, tmp_path: Path, proton_tree: Path
) -> None:
    launcher = tmp_path / "umu-run"
    launcher.write_text("#!/bin/sh\nexit 23\n")
    launcher.chmod(0o700)
    executable = tmp_path / "synthetic.exe"
    executable.touch()
    env = source_environment(checkout)
    env.update(HOME=str(tmp_path), PATH=str(tmp_path) + os.pathsep + os.defpath)
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env[name] = str(tmp_path / name)
    worker = checkout / "src/protonrun/launch/worker.py"
    worker.write_text(
        worker.read_text().replace(
            "def main() -> None:\n",
            "def main() -> None:\n"
            "    assert sys.flags.isolated and sys.flags.no_site\n"
            "    assert os.getcwd() == '/' and 'PYTHONPATH' not in os.environ\n",
        )
    )
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "protonrun.cli",
            "launch",
            "--isolated",
            "--proton",
            str(proton_tree),
            str(executable),
        ],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 23, result.stderr
