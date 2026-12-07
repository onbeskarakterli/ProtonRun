"""Resolve internal dependencies and enforce the package layering rules."""

import ast
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name

APP = "protonrun"
PRESENTATION = {"gui", "desktop"}
ADAPTERS = {"launch", "storage", "proton", "graphics", "modifications"}
GRAPHICAL = {"gi", "gtk", "gtk4", "libadwaita", "pygobject", "gi_repository", "adw"}
DYNAMIC_LOADERS = {"importlib.import_module", "builtins.__import__", "__import__"}


@dataclass(frozen=True)
class Import:
    target: str
    line: int
    package: str | None = None


def qualified_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{qualified_name(node.value)}.{node.attr}"
    return ""


def imported_bindings(node: ast.AST) -> Iterator[tuple[str, str]]:
    if isinstance(node, ast.Import):
        for entry in node.names:
            root = entry.name.split(".")[0]
            yield (entry.asname, entry.name) if entry.asname else (root, root)
    elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
        for entry in node.names:
            yield entry.asname or entry.name, f"{node.module}.{entry.name}"


def aliases(tree: ast.Module) -> dict[str, str]:
    bindings: dict[str, str] = {}
    for node in ast.walk(tree):
        bindings.update(imported_bindings(node))
    return bindings


def literal(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def call_argument(node: ast.Call, position: int, name: str) -> ast.expr | None:
    if len(node.args) > position:
        return node.args[position]
    return next((entry.value for entry in node.keywords if entry.arg == name), None)


def dynamic_literal(node: ast.Call, loader: str) -> Import | None:
    argument = call_argument(node, 0, "name")
    target = literal(argument) if argument is not None else None
    if not target:
        return None
    if loader == "importlib.import_module":
        package_arg = call_argument(node, 1, "package")
        package = literal(package_arg) if package_arg is not None else None
        if not target.startswith(".") or package is not None:
            return Import(target, node.lineno, package)
        return None
    level = call_argument(node, 4, "level")
    if level is None:
        return Import(target, node.lineno)
    if isinstance(level, ast.Constant) and isinstance(level.value, int):
        return Import("." * level.value + target, node.lineno)
    return None


def import_members(
    node: ast.Call, entry: Import, known: set[str], declared: bool
) -> Iterator[Import]:
    fromlist = call_argument(node, 3, "fromlist")
    if fromlist is None or isinstance(fromlist, ast.Constant) and fromlist.value is None:
        return
    if not isinstance(fromlist, (ast.List, ast.Tuple, ast.Set)):
        if not declared:
            raise ValueError(f"{node.lineno}: declare computed import destinations")
        return
    base = resolve_name(entry.target, entry.package)
    for item in fromlist.elts:
        member = literal(item)
        if member is None and not declared:
            raise ValueError(f"{node.lineno}: declare computed import destinations")
        target = f"{base}.{member}"
        if target in known:
            yield Import(target, node.lineno)


def dynamic_imports(
    node: ast.Call,
    bindings: dict[str, str],
    declarations: dict[int, list[str]],
    package: str | None,
    known: set[str],
) -> Iterator[Import]:
    name = qualified_name(node.func)
    root, dot, member = name.partition(".")
    loader = bindings.get(root, root) + dot + member
    if loader not in DYNAMIC_LOADERS:
        return
    if declarations.get(node.lineno):
        yield from (Import(item, node.lineno) for item in declarations[node.lineno])
    entry = dynamic_literal(node, loader)
    if entry is None:
        if not declarations.get(node.lineno):
            raise ValueError(f"{node.lineno}: declare computed import destinations")
        return
    yield entry
    if loader != "importlib.import_module":
        resolved = Import(entry.target, entry.line, package)
        yield from import_members(node, resolved, known, bool(declarations.get(node.lineno)))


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
    bindings = aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (Import(item.name, node.lineno) for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield from static_from(node, package, known)
        elif isinstance(node, ast.Call):
            yield from dynamic_imports(node, bindings, declarations, package, known)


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
    origin, destination = layer(source), layer(target)
    if origin == destination:
        return True
    if origin == "core" or not origin:
        return False
    if origin in ADAPTERS:
        return destination == "core"
    return destination in ADAPTERS | {"core"}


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
        if module == APP or layer(module):
            yield from boundary_issues(module, edges[module])
    yield from graphical_issues(edges, graphics_users)
    yield from cycle_issues(edges)


def graphical_issues(edges: dict[str, set[str]], graphics_users: set[str]) -> Iterator[str]:
    for module in sorted(edges):
        protected = module == APP or layer(module) in {"core", "cli"}
        if protected and reachable_graphics(module, edges, graphics_users):
            yield f"{module}: core and CLI must be independent of graphical dependencies"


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
