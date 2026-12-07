"""Locate canonical metadata for a checkout or an installed distribution."""

import tomllib
from importlib.metadata import distribution
from pathlib import Path


def source_root() -> Path | None:
    root = Path(__file__).resolve().parents[2]
    if root.name == "src" and (root.parent / "pyproject.toml").is_file():
        return root
    return None


def project_metadata() -> tuple[str, str]:
    root = source_root()
    if root is None:
        package = distribution("protonrun")
        return package.version, package.metadata["Summary"]

    with (root.parent / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    version = project["version"]
    description = project["description"]
    if project["name"].lower() != "protonrun" or not all(
        isinstance(value, str) and value for value in (version, description)
    ):
        raise ValueError("Invalid ProtonRun project metadata")
    return str(version), str(description)
