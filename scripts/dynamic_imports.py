"""Validate statically identifiable Python dynamic import sites."""

import ast
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from importlib.util import resolve_name

DYNAMIC_LOADERS = {"importlib.import_module", "builtins.__import__", "__import__"}
LOADER_MODULES = {"importlib", "builtins"}
UNSUPPORTED = {"__builtins__", "eval", "exec", "builtins.eval", "builtins.exec"}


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
    elif isinstance(node, ast.ImportFrom):
        for entry in node.names:
            yield entry.asname or entry.name, f"{'.' * node.level}{node.module or ''}.{entry.name}"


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
        return import_module_literal(node, target)
    level = call_argument(node, 4, "level")
    if level is None:
        return Import(target, node.lineno)
    if isinstance(level, ast.Constant) and isinstance(level.value, int):
        return Import("." * level.value + target, node.lineno)
    return None


def import_module_literal(node: ast.Call, target: str) -> Import | None:
    package_arg = call_argument(node, 1, "package")
    if isinstance(package_arg, ast.Name) and package_arg.id == "__package__":
        return Import(target, node.lineno)
    package = literal(package_arg) if package_arg is not None else None
    if not target.startswith(".") or package is not None:
        return Import(target, node.lineno, package)
    return None


def local_bindings(node: ast.AST) -> Iterator[str]:
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        yield node.id
    if isinstance(node, ast.arg):
        yield node.arg
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        yield node.name
    if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        yield node.name
    if isinstance(node, ast.MatchMapping) and node.rest:
        yield node.rest


def loader_bindings(tree: ast.Module) -> dict[str, str]:
    imports = [binding for node in ast.walk(tree) for binding in imported_bindings(node)]
    if any(name == "*" for name, _ in imports):
        raise ValueError("wildcard imports obscure dynamic import bindings")
    loaders = DYNAMIC_LOADERS | LOADER_MODULES | UNSUPPORTED
    tracked = {name: target for name, target in imports if target in loaders}
    tracked.setdefault("__import__", "__import__")
    tracked["__package__"] = "__package__"
    require_stable_bindings(tree, imports, tracked)
    return tracked


def require_stable_bindings(
    tree: ast.Module, imports: list[tuple[str, str]], tracked: dict[str, str]
) -> None:
    imported = Counter(name for name, _ in imports)
    rebound = {name for node in ast.walk(tree) for name in local_bindings(node)}
    for name in sorted(tracked):
        if name in rebound or imported[name] > 1:
            raise ValueError(f"reassigned or shadowed dynamic import binding {name!r}")
    for special in ("__import__", "__package__"):
        if imported[special] and tracked[special] == special:
            raise ValueError(f"shadowed dynamic import binding {special!r}")


def resolved_binding(node: ast.expr, bindings: dict[str, str]) -> str:
    root, dot, member = qualified_name(node).partition(".")
    return bindings.get(root, root) + dot + member


def dynamic_sites(tree: ast.Module, bindings: dict[str, str]) -> Iterator[tuple[ast.Call, str]]:
    for parent in ast.walk(tree):
        for node in ast.iter_child_nodes(parent):
            if not isinstance(node, (ast.Name, ast.Attribute)):
                continue
            target = resolved_binding(node, bindings)
            site = validate_reference(node, parent, target)
            if site is not None:
                yield site, target


def validate_reference(
    node: ast.Name | ast.Attribute, parent: ast.AST, target: str
) -> ast.Call | None:
    if target in LOADER_MODULES and isinstance(parent, ast.Attribute):
        if isinstance(parent.ctx, ast.Load):
            return None
    if target in DYNAMIC_LOADERS and isinstance(parent, ast.Call) and parent.func is node:
        return parent
    if target in LOADER_MODULES | DYNAMIC_LOADERS | UNSUPPORTED:
        raise ValueError(f"{node.lineno}: unsupported dynamic import reference {target!r}")
    return None


def declared_edges(values: list[str], known: set[str], line: int) -> Iterator[Import]:
    if not values or len(set(values)) != len(values):
        raise ValueError(f"{line}: declare a nonempty list of unique dynamic import destinations")
    for target in values:
        if not valid_name(target) or target not in known:
            raise ValueError(f"{line}: invalid or unresolved declared destination {target!r}")
        yield Import(target, line)


def valid_name(target: str) -> bool:
    return all(part.isidentifier() for part in target.split("."))


def checked_dynamic_imports(
    tree: ast.Module, package: str | None, known: set[str], declarations: dict[int, list[str]]
) -> Iterator[Import]:
    sites = list(dynamic_sites(tree, loader_bindings(tree)))
    locations = Counter(node.lineno for node, _ in sites)
    for line in sorted(declarations):
        if locations[line] != 1:
            raise ValueError(f"{line}: declaration requires exactly one dynamic import call")
    for node, loader in sites:
        yield from checked_site(node, loader, package, known, declarations.get(node.lineno))


def checked_site(
    node: ast.Call, loader: str, package: str | None, known: set[str], declared: list[str] | None
) -> Iterator[Import]:
    line = node.lineno
    reject_unpacked_arguments(node)
    entry = dynamic_literal(node, loader)
    members: list[Import] = []
    computed = entry is None
    if entry is not None:
        target = resolve_name(entry.target, entry.package or package)
        yield resolved_literal(target, line, known)
        if loader != "importlib.import_module":
            computed, members = fromlist_targets(node, target, known)
    yield from members
    if computed and declared is None:
        raise ValueError(f"{line}: declare computed import destinations")
    if not computed and declared is not None:
        raise ValueError(f"{line}: stale declaration on a literal dynamic import")
    if declared is not None:
        yield from declared_edges(declared, known, line)


def reject_unpacked_arguments(node: ast.Call) -> None:
    if any(isinstance(argument, ast.Starred) for argument in node.args):
        raise ValueError(f"{node.lineno}: unsupported unpacked dynamic import arguments")
    if any(keyword.arg is None for keyword in node.keywords):
        raise ValueError(f"{node.lineno}: unsupported unpacked dynamic import arguments")


def resolved_literal(target: str, line: int, known: set[str]) -> Import:
    if not valid_name(target):
        raise ValueError(f"{line}: invalid dynamic import destination {target!r}")
    root = target.partition(".")[0]
    if any(name == root or name.startswith(root + ".") for name in known):
        if target not in known and not any(name.startswith(target + ".") for name in known):
            raise ValueError(f"{line}: unresolved internal dynamic import {target!r}")
    return Import(target, line)


def fromlist_targets(node: ast.Call, target: str, known: set[str]) -> tuple[bool, list[Import]]:
    fromlist = call_argument(node, 3, "fromlist")
    if fromlist is None or isinstance(fromlist, ast.Constant) and fromlist.value is None:
        return False, []
    if not isinstance(fromlist, (ast.List, ast.Tuple)):
        return True, []
    members = [literal(item) for item in fromlist.elts]
    edges = [Import(f"{target}.{member}", node.lineno) for member in members]
    return None in members or "*" in members, [entry for entry in edges if entry.target in known]
