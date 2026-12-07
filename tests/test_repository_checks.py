import subprocess
import tomllib
from pathlib import Path

import pytest

from protonrun.cli import main
from scripts.architecture import check_repository
from scripts.check_docs import documentation_issues
from scripts.check_package import unexpected_artifacts

ROOT = Path(__file__).resolve().parents[1]


def test_version_command_uses_canonical_metadata(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    monkeypatch.setattr("sys.argv", ["protonrun", "--version"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == project["version"]


def test_source_inventory_includes_extensionless_and_overrides(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.protonrun.architecture]\n"
        'python-entry-points = ["extra"]\n'
        'generated-files = ["generated.py"]\n'
        "vendor-files = []\n"
        "[tool.protonrun.architecture.dynamic-imports]\n",
        encoding="utf-8",
    )
    oversized = "# padding\n" * 401
    (tmp_path / "tool").write_text("#!/usr/bin/env python3\n" + oversized, encoding="utf-8")
    (tmp_path / "extra").write_text(oversized, encoding="utf-8")
    (tmp_path / "generated.py").write_text(oversized, encoding="utf-8")
    (tmp_path / "other.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    issues = list(check_repository(tmp_path))
    assert {issue.split(":")[0] for issue in issues} == {"tool", "extra", "other.sh"}


def test_markdown_links_and_anchors(tmp_path: Path) -> None:
    page = Path("page.md")
    (tmp_path / page).write_text(
        "# Topic\n\n# Topic\n\n"
        "[valid][section]\n[missing](other.md)\n[bad](#absent)\n"
        "`[ignored](invalid.md)`\n\n[section]: #topic-1\n",
        encoding="utf-8",
    )
    assert list(documentation_issues(tmp_path, [page])) == [
        "page.md: missing local target other.md",
        "page.md: missing anchor #absent",
    ]


def test_artifact_gate_detects_stale_output(tmp_path: Path) -> None:
    (tmp_path / "dist").mkdir()
    (tmp_path / "stale.whl").touch()
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "ignored.whl").touch()
    assert unexpected_artifacts(tmp_path) == [Path("dist"), Path("stale.whl")]


@pytest.mark.parametrize("lines", [150, 151])
def test_readme_maximum_counts_physical_lines(tmp_path: Path, lines: int) -> None:
    readme = Path("README.md")
    (tmp_path / readme).write_bytes(b"# Intro\r\n" + b"\r" * (lines - 2) + b"Last")
    issues = list(documentation_issues(tmp_path, [readme]))
    assert issues == (["README.md: 151 physical lines exceed 150"] if lines == 151 else [])


@pytest.mark.parametrize(
    ("path", "line", "value", "message"),
    [
        ("missing.py", "1", '["peer"]', "unknown or excluded source"),
        ("caller.py", "0", '["peer"]', "invalid dynamic import source line"),
        ("caller.py", "01", '["peer"]', "invalid dynamic import source line"),
        ("caller.py", "1", '"peer"', "destinations must be a list"),
    ],
)
def test_declaration_inventory_diagnostics(
    tmp_path: Path, path: str, line: str, value: str, message: str
) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.protonrun.architecture]\n"
        "python-entry-points = []\ngenerated-files = []\nvendor-files = []\n"
        f'[tool.protonrun.architecture.dynamic-imports."{path}"]\n"{line}" = {value}\n',
        encoding="utf-8",
    )
    (tmp_path / "caller.py").write_text("__import__(target)\n", encoding="utf-8")
    assert any(message in item for item in check_repository(tmp_path))
