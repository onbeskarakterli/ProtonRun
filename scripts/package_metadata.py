"""Compare embedded distribution metadata with the canonical project table."""

import tomllib
from collections import Counter
from collections.abc import Callable
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

from packaging.markers import Marker
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version


def project_metadata(root: Path) -> dict[str, Any]:
    with (root / "pyproject.toml").open("rb") as stream:
        project: dict[str, Any] = tomllib.load(stream)["project"]
    return project


def expected_requirements(project: dict[str, Any]) -> Counter[Requirement]:
    expected = Counter(Requirement(value) for value in project.get("dependencies", []))
    for group, dependencies in project.get("optional-dependencies", {}).items():
        extra = f'extra == "{canonicalize_name(group)}"'
        for value in dependencies:
            requirement = Requirement(value)
            condition = f"({requirement.marker}) and {extra}" if requirement.marker else extra
            requirement.marker = Marker(condition)
            expected[requirement] += 1
    return expected


def check_dependencies(requirements: list[str], extras: list[str], project: dict[str, Any]) -> None:
    expected_groups = Counter(
        canonicalize_name(group) for group in project.get("optional-dependencies", {})
    )
    if Counter(map(canonicalize_name, extras)) != expected_groups:
        raise ValueError("Optional dependency groups differ from canonical metadata")
    expected = expected_requirements(project)
    actual = Counter(Requirement(value) for value in requirements)
    if actual != expected:
        missing = sorted(map(str, (expected - actual).elements()))
        unexpected = sorted(map(str, (actual - expected).elements()))
        raise ValueError(f"Requirements differ: missing {missing}, unexpected {unexpected}")


def check_metadata(data: bytes, project: dict[str, Any]) -> None:
    metadata = BytesParser(policy=policy.default).parsebytes(data)
    expected = {
        "Name": project["name"],
        "Version": project["version"],
        "Summary": project["description"],
        "Requires-Python": project["requires-python"],
        "License-Expression": project["license"],
        "Maintainer": ", ".join(item["name"] for item in project["maintainers"]),
    }
    conversions: dict[str, Callable[[str], object]] = {
        "Name": canonicalize_name,
        "Version": Version,
        "Requires-Python": SpecifierSet,
    }
    for field, value in expected.items():
        actual = metadata[field]
        convert = conversions.get(field, str)
        if actual is None or convert(actual) != convert(value):
            raise ValueError(f"{field}: expected {value!r}, got {actual!r}")
    if set(metadata.get_all("Project-URL", [])) != {
        f"{label}, {url}" for label, url in project["urls"].items()
    }:
        raise ValueError("Package project URLs differ from canonical metadata")
    check_dependencies(
        metadata.get_all("Requires-Dist", []), metadata.get_all("Provides-Extra", []), project
    )
