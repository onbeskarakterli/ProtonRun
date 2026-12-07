from pathlib import Path

import pytest

from scripts.check_package import build_and_verify, check_contents
from scripts.package_metadata import check_dependencies, check_metadata, project_metadata

ROOT = Path(__file__).resolve().parents[1]
PROJECT = {
    "dependencies": ["some_lib>=1,<2; python_version < '3.13'"],
    "optional-dependencies": {
        "Dev_Tools": ["testing>=2; sys_platform == 'linux' or sys_platform == 'darwin'"],
        "docs": [],
    },
}
RUNTIME = 'Some-Lib <2,>=1; python_version < "3.13"'
OPTIONAL = (
    'testing>=2; (sys_platform == "linux" or sys_platform == "darwin") and extra == "dev-tools"'
)


def test_isolated_distribution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "sitecustomize.py").write_text("raise SystemExit('inherited Python path')\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    build_and_verify(ROOT)


def test_dependency_comparison_accepts_normalized_requirements() -> None:
    check_dependencies([OPTIONAL, RUNTIME], ["dev_tools", "docs"], PROJECT)


@pytest.mark.parametrize(
    ("requirements", "extras", "message"),
    [
        ([OPTIONAL], ["dev-tools", "docs"], "missing"),
        ([RUNTIME], ["dev-tools", "docs"], "missing"),
        (
            [RUNTIME, OPTIONAL, "unexpected; extra == 'dev-tools'"],
            ["dev-tools", "docs"],
            "unexpected",
        ),
        ([RUNTIME.replace(">=1", ">=0"), OPTIONAL], ["dev-tools", "docs"], "Requirements differ"),
        ([RUNTIME.replace("3.13", "3.12"), OPTIONAL], ["dev-tools", "docs"], "Requirements differ"),
        (
            [RUNTIME, OPTIONAL.replace("and extra", "or extra")],
            ["dev-tools", "docs"],
            "Requirements differ",
        ),
        ([RUNTIME, OPTIONAL], ["dev-tools"], "groups differ"),
        ([RUNTIME, OPTIONAL], ["dev-tools", "docs", "other"], "groups differ"),
    ],
)
def test_dependency_mismatches(requirements: list[str], extras: list[str], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        check_dependencies(requirements, extras, PROJECT)


def test_rejects_bad_embedded_version() -> None:
    project = project_metadata(ROOT)
    data = f"Name: {project['name']}\nVersion: 999.0\n\n".encode()
    with pytest.raises(ValueError, match="Version: expected"):
        check_metadata(data, project)


@pytest.mark.parametrize("names", [["cli.py", "cli.py"], ["cli.py", "unexpected.dll"], []])
def test_archive_rejects_unexpected_or_missing_contents(names: list[str]) -> None:
    with pytest.raises(ValueError, match="missing .* unexpected or duplicate"):
        check_contents(names, {"cli.py"}, Path("protonrun.whl"))


@pytest.mark.parametrize(
    ("header", "value", "message"),
    [
        ("License-Expression", "MIT", "License-Expression: expected"),
        ("Maintainer", "Unknown", "Maintainer: expected"),
        ("Project-URL", "Repository, https://example.invalid", "URLs differ"),
    ],
)
def test_rejects_other_canonical_metadata_mismatches(header: str, value: str, message: str) -> None:
    project = project_metadata(ROOT)
    metadata = {
        "Name": project["name"],
        "Version": project["version"],
        "Summary": project["description"],
        "Requires-Python": project["requires-python"],
        "License-Expression": project["license"],
        "Maintainer": project["maintainers"][0]["name"],
    }
    metadata[header] = value
    data = "\n".join(f"{key}: {value}" for key, value in metadata.items()) + "\n\n"
    with pytest.raises(ValueError, match=message):
        check_metadata(data.encode(), project)
