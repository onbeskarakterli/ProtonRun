"""Inventory repository sources and run architecture enforcement."""

import ast
import re
import subprocess
import tokenize
import tomllib
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from scripts.architecture_imports import dependency_issues
from scripts.architecture_metrics import measure

PYTHON_SHEBANG = re.compile(rb"^#![^\r\n]*\bpython(?:[23](?:\.\d+)?)?(?=\s|$)")
OTHER_SCRIPTS = {".sh", ".bash", ".zsh", ".fish", ".js", ".ts", ".rb", ".pl", ".lua"}


def repository_paths(root: Path) -> list[Path]:
    result = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root
    )
    return sorted({Path(name.decode()) for name in result.split(b"\0") if name})


def module_name(path: Path) -> tuple[str, str | None]:
    parts = list(path.with_suffix("").parts)
    if parts[0] == "src":
        parts.pop(0)
    if parts[-1] == "__init__":
        name = ".".join(parts[:-1])
        return name, name
    return ".".join(parts), ".".join(parts[:-1]) or None


def source_kind(root: Path, path: Path, entries: set[Path]) -> str:
    if path.suffix in {".py", ".pyw", ".pyi"} or path in entries:
        return "python"
    with (root / path).open("rb") as stream:
        first_line = stream.readline(512)
    if PYTHON_SHEBANG.match(first_line):
        return "python"
    if path.suffix in OTHER_SCRIPTS or first_line.startswith(b"#!"):
        return "unsupported"
    return "other"


def architecture_settings(root: Path) -> dict[str, Any]:
    with (root / "pyproject.toml").open("rb") as stream:
        config = tomllib.load(stream)
    settings: dict[str, Any] = config["tool"]["protonrun"]["architecture"]
    return settings


def paths_from(settings: dict[str, Any], *keys: str) -> set[Path]:
    return {Path(path) for key in keys for path in settings[key]}


def check_repository(root: Path) -> Iterator[str]:
    settings = architecture_settings(root)
    entries = paths_from(settings, "python-entry-points")
    exclusions = paths_from(settings, "generated-files", "vendor-files")
    known = {path for path in repository_paths(root) if (root / path).is_file()}
    for missing in sorted((entries | exclusions) - known):
        yield f"{missing}: stale architecture inventory entry"
    for path in sorted(exclusions & known):
        print(f"Architecture exclusion: {path}")
    sources = {}
    for path in sorted(known - exclusions):
        if (root / path).is_symlink():
            yield f"{path}: repository source inventory does not allow symlinks"
            continue
        kind = source_kind(root, path, entries)
        if kind == "unsupported":
            yield f"{path}: define a pinned parser and measurement mapping for this script"
        if kind == "python":
            sources[path] = settings["dynamic-imports"].get(path.as_posix(), {})
    yield from stale_declaration_files(settings["dynamic-imports"], sources)
    yield from inspect_sources(root, sources)


def stale_declaration_files(
    declarations: dict[str, Any], sources: dict[Path, Any]
) -> Iterator[str]:
    for file in sorted(declarations.keys() - {p.as_posix() for p in sources}):
        yield f"{file}: dynamic import declaration refers to an unknown or excluded source"


def declaration_lines(declarations: dict[str, list[str]]) -> dict[int, list[str]]:
    edges = {}
    for line, targets in declarations.items():
        if not re.fullmatch(r"[1-9][0-9]*", line):
            raise ValueError(f"invalid dynamic import source line {line!r}")
        if not isinstance(targets, list) or not all(isinstance(item, str) for item in targets):
            raise ValueError(f"{line}: dynamic import destinations must be a list of strings")
        edges[int(line)] = targets
    return edges


def inspect_sources(root: Path, sources: dict[Path, dict[str, list[str]]]) -> Iterator[str]:
    metrics: Counter[str] = Counter()
    parsed = {}
    for path, declarations in sources.items():
        name, package = module_name(path)
        with tokenize.open(root / path) as stream:
            source = stream.read()
        tree = ast.parse(source, filename=str(path), feature_version=(3, 11))
        try:
            edges = declaration_lines(declarations)
        except ValueError as error:
            yield f"{path}: {error}"
            edges = {}
        if name in parsed:
            yield f"{path}: duplicate module identity {name}"
        parsed[name] = tree, package, edges
        for item in measure(source, tree):
            metrics[item.kind] = max(metrics[item.kind], item.value)
            if (violation := item.violation()) is not None:
                yield f"{path}:{violation}"
    yield from dependency_issues(parsed)
    print(f"Architecture: {len(sources)} Python files, maxima {dict(sorted(metrics.items()))}")
