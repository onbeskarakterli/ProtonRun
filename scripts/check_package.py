"""Build the distribution in temporary storage and validate its metadata."""

import configparser
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from packaging.utils import canonicalize_name, parse_sdist_filename, parse_wheel_filename
from packaging.version import Version

from scripts.package_metadata import check_metadata, project_metadata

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


def unexpected_artifacts(root: Path) -> list[Path]:
    found = []
    for directory, children, files in os.walk(root):
        children[:] = [name for name in children if name not in LOCAL_DIRS]
        for name in children + files:
            if name in ARTIFACT_DIRS or name.lower().endswith(ARTIFACT_SUFFIXES):
                found.append((Path(directory) / name).relative_to(root))
    return sorted(found)


def check_contents(actual: list[str], expected: set[str], archive: Path) -> None:
    if len(actual) != len(expected) or set(actual) != expected:
        missing = sorted(expected - set(actual))
        unexpected = sorted(set(actual) - expected)
        raise ValueError(f"{archive.name}: missing {missing}, unexpected or duplicate {unexpected}")


def wheel_payload(inputs: dict[str, Path], directory: str, licenses: list[str]) -> dict[str, Path]:
    payload = {
        name.removeprefix("src/"): file for name, file in inputs.items() if name.startswith("src/")
    }
    payload.update({f"{directory}/licenses/{name}": inputs[name] for name in licenses})
    return payload


def validate_wheel(path: Path, project: dict[str, Any], inputs: dict[str, Path]) -> None:
    name, version, build, tags = parse_wheel_filename(path.name)
    if (
        (name, version) != identity(project)
        or build
        or {str(tag) for tag in tags} != {"py3-none-any"}
    ):
        raise ValueError(f"Unexpected wheel filename: {path.name}")
    directory = f"{path.name.split('-', 2)[0]}-{version}.dist-info"
    files = {f"{directory}/{item}" for item in ("METADATA", "WHEEL", "RECORD", "entry_points.txt")}
    payload = wheel_payload(inputs, directory, project["license-files"])
    with zipfile.ZipFile(path) as wheel:
        check_contents(wheel.namelist(), files | payload.keys(), path)
        for member, file in payload.items():
            if wheel.read(member) != file.read_bytes():
                raise ValueError(f"Wheel payload differs from {member}")
        check_metadata(wheel.read(f"{directory}/METADATA"), project)
        config = configparser.ConfigParser()
        config.read_string(wheel.read(f"{directory}/entry_points.txt").decode())
        if dict(config["console_scripts"]) != project["scripts"]:
            raise ValueError("Console scripts differ from canonical metadata")


def identity(project: dict[str, Any]) -> tuple[str, Version]:
    return canonicalize_name(project["name"]), Version(project["version"])


def validate_sdist(path: Path, project: dict[str, Any], inputs: dict[str, Path]) -> None:
    if parse_sdist_filename(path.name) != identity(project):
        raise ValueError(f"Unexpected sdist filename: {path.name}")
    prefix = path.name.removesuffix(".tar.gz")
    with tarfile.open(path) as archive:
        members = archive.getmembers()
        if any(not entry.isfile() for entry in members):
            raise ValueError(f"{path.name}: unexpected non-regular archive entry")
        expected = {f"{prefix}/{name}" for name in inputs.keys() | {"PKG-INFO"}}
        check_contents([item.name for item in members], expected, path)
        for name, file in inputs.items():
            if read_sdist_member(archive, f"{prefix}/{name}") != file.read_bytes():
                raise ValueError(f"Source distribution payload differs from {name}")
        check_metadata(read_sdist_member(archive, f"{prefix}/PKG-INFO"), project)


def read_sdist_member(archive: tarfile.TarFile, name: str) -> bytes:
    stream = archive.extractfile(name)
    if stream is None:
        raise ValueError(f"Source distribution is missing {name}")
    with stream:
        return stream.read()


def isolated_environment() -> dict[str, str]:
    return {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("PYTHON", "PIP_")) and name != "VIRTUAL_ENV"
    }


def verify_entry_point(wheel: Path, target: Path, project: dict[str, Any]) -> None:
    env = isolated_environment()
    cwd = target.parent
    subprocess.run(
        [sys.executable, "-I", "-m", "venv", "--without-pip", str(target)],
        cwd=cwd,
        env=env,
        check=True,
    )
    python = target / "bin" / "python"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "--python",
            str(python),
            "install",
            "--no-index",
            "--no-cache-dir",
            "--no-deps",
            str(wheel),
        ],
        cwd=cwd,
        env=env,
        check=True,
    )
    (command,) = project["scripts"]
    probe = (
        "import sys; from importlib.metadata import distribution; "
        "from pathlib import Path; dist = distribution(sys.argv[1]); "
        "assert Path(dist.locate_file('')).resolve().is_relative_to(Path(sys.prefix).resolve()); "
        "assert (dist.metadata['Name'], dist.version) == (sys.argv[1], sys.argv[2]); "
        "from threading import Event; "
        "from protonrun.core.commands import Command; "
        "from protonrun.launch.process import execute; "
        "command = Command((sys.executable, '-I', '-c', 'raise SystemExit(23)'), Path.cwd(), {}); "
        "assert execute(command, (), Event()).code == 23"
    )
    subprocess.run(
        [str(python), "-I", "-c", probe, project["name"], project["version"]],
        cwd=cwd,
        env=env,
        check=True,
    )
    output = subprocess.check_output(
        [str(target / "bin" / command), "--version"],
        cwd=cwd,
        env=env,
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
        for name in ("pyproject.toml", "README.md", *project["license-files"]):
            shutil.copyfile(root / name, source / name)
        shutil.copytree(root / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__"))
        inputs = {
            path.relative_to(source).as_posix(): path
            for path in source.rglob("*")
            if path.is_file()
        }
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "build",
                "--no-isolation",
                "--outdir",
                str(output),
                str(source),
            ],
            env=isolated_environment(),
            check=True,
        )
        (wheel,) = output.glob("*.whl")
        (sdist,) = output.glob("*.tar.gz")
        validate_wheel(wheel, project, inputs)
        validate_sdist(sdist, project, inputs)
        verify_entry_point(wheel, temporary / "installed", project)
        print(f"Verified Python wheel, sdist and installed command: {project['version']}")
