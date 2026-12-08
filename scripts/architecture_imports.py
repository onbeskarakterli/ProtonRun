"""Resolve internal dependencies and enforce the package layering rules."""

import ast
from collections.abc import Iterable, Iterator, Mapping
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name

from scripts.dynamic_imports import Import, checked_dynamic_imports

APP = "protonrun"
ADAPTERS = {"launch", "storage", "proton", "prefixes", "graphics", "modifications"}
GRAPHICAL = {"gi", "gtk", "gtk4", "libadwaita", "pygobject", "gi_repository", "adw"}
POLICIES = {
    "": set(),
    "core": {"core"},
    "cli": ADAPTERS | {"core", "cli", "infrastructure"},
    "gui": ADAPTERS | {"core", "gui"},
    "desktop": ADAPTERS | {"core", "desktop"},
    **{adapter: {"core", adapter} for adapter in ADAPTERS},
    "infrastructure": {"infrastructure"},
    "launch": {"core", "launch", "infrastructure"},
    "prefixes": {"core", "prefixes", "infrastructure"},
    "modifications": {"core", "modifications", "infrastructure"},
    "storage": {"core", "storage", "infrastructure"},
}


def static_from(node: ast.ImportFrom, package: str | None, known: set[str]) -> Iterator[Import]:
    base = resolve_name("." * node.level + (node.module or ""), package)
    children = [f"{base}.{item.name}" for item in node.names]
    explicit_submodules = [child for child in children if child in known]
    if node.module or not explicit_submodules:
        yield Import(base, node.lineno)
    yield from (Import(child, node.lineno) for child in explicit_submodules)


def imports(
    tree: ast.Module, package: str | None, known: set[str], declarations: dict[int, list[str]]
) -> Iterator[Import]:
    yield from checked_dynamic_imports(tree, package, known, declarations)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (Import(item.name, node.lineno) for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield from static_from(node, package, known)


def internal_edges(source: str, target: str, known: set[str]) -> Iterator[str]:
    parts = target.split(".")
    for end in range(1, len(parts)):
        parent = ".".join(parts[:end])
        if parent in known and parent != source and not source.startswith(parent + "."):
            yield parent
    if target in known:
        yield target


def layer(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 and parts[0] == APP else ""


def allowed(source: str, target: str) -> bool:
    if target == APP:
        return True
    return layer(target) in POLICIES.get(layer(source), set())


def reachable_graphics(module: str, edges: dict[str, set[str]], graphics_users: set[str]) -> bool:
    remaining = [module]
    visited: set[str] = set()
    while remaining:
        node = remaining.pop()
        if node in graphics_users:
            return True
        if node not in visited:
            visited.add(node)
            remaining.extend(edges[node] - visited)
    return False


def resolved_targets(
    tree: ast.Module, package: str | None, known: set[str], declarations: dict[int, list[str]]
) -> Iterator[str]:
    for entry in imports(tree, package, known, declarations):
        yield resolve_name(entry.target, entry.package or package)


def dependency_issues(
    parsed: Mapping[str, tuple[ast.Module, str | None, dict[int, list[str]]]],
) -> Iterator[str]:
    edges: dict[str, set[str]] = {module: set() for module in parsed}
    graphics_users: set[str] = set()
    known = set(parsed)
    for module, (tree, package, declarations) in parsed.items():
        try:
            targets = list(resolved_targets(tree, package, known, declarations))
        except (ValueError, ImportError) as error:
            yield f"{module}: {error}"
            continue
        if any(target.split(".")[0].lower() in GRAPHICAL for target in targets):
            graphics_users.add(module)
        for target in targets:
            edges[module].update(internal_edges(module, target, known))
        yield from application_issues(module, edges[module])
    for module in sorted(graphics_users):
        if layer(module) != "gui":
            yield f"{module}: graphical imports are restricted to protonrun.gui"
    yield from graphical_issues(edges, graphics_users)
    yield from cycle_issues(edges)


def graphical_issues(edges: dict[str, set[str]], graphics_users: set[str]) -> Iterator[str]:
    for module in sorted(edges):
        protected = module == APP or layer(module) in {"core", "cli"}
        if protected and reachable_graphics(module, edges, graphics_users):
            yield f"{module}: core and CLI must be independent of graphical dependencies"


def application_issues(module: str, dependencies: set[str]) -> Iterator[str]:
    if module != APP and not layer(module):
        return
    if layer(module) not in POLICIES:
        yield f"{module}: unknown architecture layer; define an explicit dependency policy"
    yield from boundary_issues(module, dependencies)


def boundary_issues(module: str, dependencies: Iterable[str]) -> Iterator[str]:
    for target in sorted(dependencies):
        if not (target == APP or target.startswith(APP + ".")):
            yield f"{module}: application code depends on repository tooling {target}"
        elif not allowed(module, target):
            yield f"{module}: forbidden dependency on {target}"


def cycle_issues(edges: dict[str, set[str]]) -> Iterator[str]:
    try:
        tuple(
            TopologicalSorter({name: sorted(edges[name]) for name in sorted(edges)}).static_order()
        )
    except CycleError as error:
        cycle = " -> ".join(error.args[1])
        yield f"circular imports: {cycle}"
