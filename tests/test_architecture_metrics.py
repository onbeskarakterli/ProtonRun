import ast

import pytest

from scripts.architecture_metrics import measure


def violations(source: str) -> list[str]:
    return [item.kind for item in measure(source, ast.parse(source)) if item.violation()]


@pytest.mark.parametrize("lines", [400, 401])
def test_file_length_counts_physical_lines(lines: int) -> None:
    source = "# comment\r\n\r" + "# padding\r" * (lines - 3) + "# last"
    assert violations(source) == (["file"] if lines == 401 else [])


@pytest.mark.parametrize(
    ("prefix", "limit", "kind"),
    [
        ("@decorator\nasync def example():\n", 60, "function"),
        ("@decorator\nclass Example:\n", 250, "class"),
    ],
)
@pytest.mark.parametrize("extra", [0, 1])
def test_definition_span_includes_decorator_and_padding(
    prefix: str, limit: int, kind: str, extra: int
) -> None:
    source = prefix + "    # padding\n" * (limit + extra - 3) + "    pass\n\n# trailing\n"
    assert violations(source) == ([kind] if extra else [])


@pytest.mark.parametrize("header", ["", "def example():\n", "class Example:\n"])
@pytest.mark.parametrize("decisions", [9, 10])
def test_complexity_limits_include_executable_bodies(header: str, decisions: int) -> None:
    source = header + ("    " * bool(header) + "assert True\n") * decisions
    assert violations(source) == (["complexity"] if decisions == 10 else [])


def test_complexity_checks_nested_definitions_separately() -> None:
    source = "def outer():\n    class Inner:\n        def method(self):\n"
    assert violations(source + "            assert True\n" * 10) == ["complexity"]


@pytest.mark.parametrize(
    ("body", "count"),
    [
        (
            "if True:\n    try:\n        with resource:\n            pass\n    finally:\n        pass\n",
            0,
        ),
        (
            "if True:\n    try:\n        with resource:\n            if True:\n                pass\n    finally:\n        pass\n",
            1,
        ),
        (
            "if True:\n    if True:\n        if True:\n            pass\n        elif False:\n            pass\n",
            0,
        ),
        (
            "if True:\n    if True:\n        if True:\n            pass\n        else:\n            if False:\n                pass\n",
            1,
        ),
        ("[i for i in values if i for j in values]\n", 0),
        ("[i if j else j for i in values if i for j in values]\n", 1),
        (
            "if True:\n    if True:\n        if True:\n            def inner():\n                if True:\n                    pass\n",
            0,
        ),
        (
            "if True:\n    if True:\n        if True:\n            def inner(x=1 if y else 2):\n                pass\n",
            1,
        ),
    ],
)
def test_nesting_boundary(body: str, count: int) -> None:
    assert violations(body).count("nesting") == count
