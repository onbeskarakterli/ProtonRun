"""Measure the AST and physical-line limits in the architecture guide."""

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from radon.visitors import ComplexityVisitor

DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
STATEMENTS = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.TryStar,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)


@dataclass(frozen=True)
class Measurement:
    kind: str
    value: int
    maximum: int
    line: int = 1

    def violation(self) -> str | None:
        if self.value <= self.maximum:
            return None
        return f"{self.line}: {self.kind} {self.value} exceeds {self.maximum}"


class BodyComplexity(ComplexityVisitor):  # type: ignore[misc]
    """Let Radon count decisions within one definition boundary."""

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        pass

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        pass

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        pass


def body_complexity(body: list[ast.stmt]) -> int:
    visitor = BodyComplexity(no_assert=False)
    for statement in body:
        visitor.visit(statement)
    return int(visitor.complexity)


def definition_children(node: ast.AST, depth: int) -> Iterator[tuple[ast.AST, int]]:
    for field, value in ast.iter_fields(node):
        level = 0 if field == "body" else depth
        children = value if isinstance(value, list) else [value]
        for child in children:
            if isinstance(child, ast.AST):
                yield child, level


def statement_children(node: ast.AST, depth: int) -> Iterator[tuple[ast.AST, int]]:
    if isinstance(node, DEFINITIONS):
        yield from definition_children(node, depth)
        return
    if isinstance(node, ast.If):
        yield node.test, depth + 1
        for child in node.body:
            yield child, depth + 1
        # The AST also uses this shape for an indented "else: if".
        for alternative in node.orelse:
            is_elif = isinstance(alternative, ast.If) and alternative.col_offset == node.col_offset
            yield alternative, depth if is_elif else depth + 1
        return
    for descendant in ast.iter_child_nodes(node):
        yield descendant, depth + int(isinstance(node, STATEMENTS))


def comprehension_depths(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    depth: int,
) -> Iterator[int]:
    level = depth
    for generator in node.generators:
        level += 1
        yield level
        yield from nesting(generator.iter, level)
        yield from nesting(generator.target, level)
        for condition in generator.ifs:
            level += 1
            yield level
            yield from nesting(condition, level)
    values = (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)
    for value in values:
        yield from nesting(value, level)


def nesting(node: ast.AST, depth: int = 0) -> Iterator[int]:
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        yield from comprehension_depths(node, depth)
        return
    if isinstance(node, ast.IfExp):
        depth += 1
    yield depth + int(isinstance(node, STATEMENTS))
    for child, child_depth in statement_children(node, depth):
        yield from nesting(child, child_depth)


def definition_metrics(tree: ast.Module) -> Iterator[Measurement]:
    yield Measurement("complexity", body_complexity(tree.body), 10)
    for node in ast.walk(tree):
        if not isinstance(node, DEFINITIONS):
            continue
        first = min((item.lineno for item in node.decorator_list), default=node.lineno)
        # Parsed definitions always have an end position.
        assert node.end_lineno is not None
        kind, limit = ("class", 250) if isinstance(node, ast.ClassDef) else ("function", 60)
        yield Measurement(kind, node.end_lineno - first + 1, limit, first)
        yield Measurement("complexity", body_complexity(node.body), 10, node.lineno)


def physical_lines(source: str) -> int:
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.count("\n") + int(bool(normalized) and not normalized.endswith("\n"))


def measure(source: str, tree: ast.Module) -> Iterator[Measurement]:
    yield Measurement("file", physical_lines(source), 400)
    yield from definition_metrics(tree)
    yield Measurement("nesting", max(nesting(tree)), 3)
