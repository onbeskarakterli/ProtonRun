"""Build the distribution in temporary storage and validate its metadata."""

import configparser
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

ARTIFACT_DIRS = {"dist", "build", "artifacts"}
ARTIFACT_SUFFIXES = (
    ".whl",
    ".tar.gz",
    ".tgz",
    ".tar.xz",
    ".tar.zst",
    ".zip",
    ".deb",
    ".rpm",
    ".dll",
    ".exe",
    ".so",
    ".egg-info",
    ".msi",
    ".appimage",
)
LOCAL_DIRS = {".git", ".venv", "venv", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__"}


def project_metadata(root: Path) -> dict[str, Any]:
    with (root / "pyproject.toml").open("rb") as stream:
        project: dict[str, Any] = tomllib.load(stream)["project"]
    return project


def unexpected_artifacts(root: Path) -> list[Path]:
    found = []
    for directory, children, files in os.walk(root):
        children[:] = [name for name in children if name not in LOCAL_DIRS]
        for name in children + files:
            if name in ARTIFACT_DIRS or name.lower().endswith(ARTIFACT_SUFFIXES):
                found.append((Path(directory) / name).relative_to(root))
    return sorted(found)


def check_metadata(data: bytes, project: dict[str, Any]) -> None:
    metadata = BytesParser(policy=policy.default).parsebytes(data)
    expected = {
        "Name": project["name"],
        "Version": project["version"],
        "Summary": project["description"],
        "Requires-Python": project["requires-python"],
        "License-Expression": project["license"],
    }
    for field, value in expected.items():
        if metadata[field] != value:
            raise ValueError(f"{field}: expected {value!r}, got {metadata[field]!r}")
    expected_maintainers = ", ".join(item["name"] for item in project["maintainers"])
    if metadata["Maintainer"] != expected_maintainers:
        raise ValueError("Package maintainer differs from canonical metadata")
    if set(metadata.get_all("Project-URL", [])) != {
        f"{label}, {url}" for label, url in project["urls"].items()
    }:
        raise ValueError("Package project URLs differ from canonical metadata")
    if any("extra ==" not in requirement for requirement in metadata.get_all("Requires-Dist", [])):
        raise ValueError("Unexpected runtime dependency")


def validate_wheel(path: Path, project: dict[str, Any]) -> None:
    with zipfile.ZipFile(path) as wheel:
        names = wheel.namelist()
        (metadata,) = [name for name in names if name.endswith(".dist-info/METADATA")]
        directory = metadata.rsplit("/", 1)[0]
        check_metadata(wheel.read(metadata), project)
        config = configparser.ConfigParser()
        config.read_string(wheel.read(f"{directory}/entry_points.txt").decode())
        if dict(config["console_scripts"]) != project["scripts"]:
            raise ValueError("Console scripts differ from canonical metadata")
        licenses = {f"{directory}/licenses/{name}" for name in project["license-files"]}
        if not licenses.issubset(names) or "protonrun/cli.py" not in names:
            raise ValueError("Wheel is missing its license or version entry point")


def validate_sdist(path: Path, project: dict[str, Any]) -> None:
    with tarfile.open(path) as archive:
        (metadata,) = [
            name
            for name in archive.getnames()
            if name.count("/") == 1 and name.endswith("/PKG-INFO")
        ]
        stream = archive.extractfile(metadata)
        if stream is None:
            raise ValueError("Source distribution is missing PKG-INFO")
        with stream:
            check_metadata(stream.read(), project)


def verify_entry_point(wheel: Path, target: Path, project: dict[str, Any]) -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-cache-dir",
            "--no-deps",
            "--target",
            str(target),
            str(wheel),
        ],
        check=True,
    )
    (command,) = project["scripts"]
    output = subprocess.check_output(
        [str(target / "bin" / command), "--version"],
        cwd=target,
        env={**os.environ, "PYTHONPATH": str(target)},
        text=True,
    )
    if output.strip() != project["version"]:
        raise ValueError(f"Installed version differs from canonical version: {output!r}")


def build_and_verify(root: Path) -> None:
    project = project_metadata(root)
    with tempfile.TemporaryDirectory(prefix="protonrun-build-") as directory:
        temporary = Path(directory)
        source = temporary / "source"
        output = temporary / "dist"
        source.mkdir()
        for name in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copyfile(root / name, source / name)
        shutil.copytree(root / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run(
            [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output), str(source)],
            check=True,
        )
        (wheel,) = output.glob("*.whl")
        (sdist,) = output.glob("*.tar.gz")
        validate_wheel(wheel, project)
        validate_sdist(sdist, project)
        verify_entry_point(wheel, temporary / "installed", project)
        print(f"Verified Python wheel, sdist and installed command: {project['version']}")
