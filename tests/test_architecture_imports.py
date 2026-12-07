import ast

import pytest

from scripts.architecture_imports import dependency_issues


def check(
    modules: dict[str, str], declarations: dict[str, dict[int, list[str]]] | None = None
) -> list[str]:
    parsed = {
        name: (
            ast.parse(source),
            name.rpartition(".")[0] or name,
            (declarations or {}).get(name, {}),
        )
        for name, source in modules.items()
    }
    return list(dependency_issues(parsed))


@pytest.mark.parametrize(
    "source",
    [
        "from . import peer",
        "if TYPE_CHECKING:\n    from . import peer",
        "def function():\n    from . import peer",
        "from importlib import import_module as load\nload('.peer', 'fixtures')",
        "import importlib as lib\nlib.import_module('fixtures.peer')",
        "__import__('fixtures.peer')",
        "__import__('peer', level=1)",
    ],
)
def test_cycles_include_relative_and_dynamic_imports(source: str) -> None:
    issues = check({"fixtures.entry": source, "fixtures.peer": "import fixtures.entry"})
    assert any("circular imports" in item for item in issues)


def test_fromlist_import_includes_submodule() -> None:
    modules = {
        "fixtures": "pass",
        "fixtures.entry": "__import__('fixtures', fromlist=['peer'])",
        "fixtures.peer": "import fixtures.entry",
    }
    assert any("circular imports" in issue for issue in check(modules))


def test_explicit_self_import_is_a_cycle() -> None:
    assert "circular imports" in check({"module": "import module"})[0]


def test_import_executes_package_initializer() -> None:
    modules = {
        "fixtures": "import other",
        "fixtures.child": "pass",
        "other": "import fixtures.child",
    }
    assert "circular imports" in check(modules)[0]


def test_implicit_ancestor_is_not_reentered() -> None:
    modules = {
        "fixtures": "import fixtures.child",
        "fixtures.child": "import fixtures.peer",
        "fixtures.peer": "pass",
    }
    assert check(modules) == []


def test_computed_import_needs_explicit_destinations() -> None:
    modules = {"entry": "__import__(target)", "peer": "import entry"}
    assert "declare computed import" in check(modules)[0]
    assert "circular imports" in check(modules, {"entry": {1: ["peer"]}})[0]


def test_adapter_can_depend_on_core() -> None:
    assert check({"protonrun.core": "pass", "protonrun.launch": "import protonrun.core"}) == []


@pytest.mark.parametrize(
    ("origin", "target"),
    [
        ("core", "launch"),
        ("launch", "graphics"),
        ("gui", "desktop"),
        ("core", "cli"),
        ("launch", "gui"),
    ],
)
def test_import_boundaries(origin: str, target: str) -> None:
    modules = {f"protonrun.{origin}": f"import protonrun.{target}", f"protonrun.{target}": "pass"}
    assert any("forbidden dependency" in issue for issue in check(modules))


@pytest.mark.parametrize("dependency", ["gi.repository", "libadwaita", "pygobject", "gtk"])
def test_cli_rejects_transitive_gui_dependencies(dependency: str) -> None:
    modules = {
        "protonrun.cli": "import protonrun.launch",
        "protonrun.launch": f"import {dependency}",
    }
    assert any(issue.startswith("protonrun.cli: core and CLI") for issue in check(modules))


@pytest.mark.parametrize(
    "source",
    [
        'loader = __import__\nloader("gi")',
        'import importlib as lib\nloader = lib.import_module\nloader("gi")',
        'from importlib import import_module as load\nimport other as load\nload("gi")',
        'from importlib import import_module as load\ndef f(load):\n    load("gi")',
        'import importlib as lib\ndef f():\n    lib = other\n    lib.import_module("gi")',
        'import importlib as lib\ngetattr(lib, "import_module")("gi")',
        "from builtins import eval as evaluate\nevaluate(source)",
    ],
)
def test_indirect_or_shadowed_loader_fails_explicitly(source: str) -> None:
    assert "dynamic import" in check({"protonrun.cli": source})[0]


@pytest.mark.parametrize(
    "source",
    [
        'from importlib import import_module as load\ndef f():\n    load(".other", __package__)',
        'if condition:\n    from builtins import __import__ as load\n    load("testpkg.other")',
    ],
)
def test_supported_imports_in_functions_and_branches(source: str) -> None:
    modules = {"testpkg.module": source, "testpkg.other": "import testpkg.module"}
    assert "circular imports" in check(modules)[0]
    modules["testpkg.other"] = "pass"
    assert check(modules) == []


@pytest.mark.parametrize(
    ("source", "lines", "message"),
    [
        ("pass", {1: ["peer"]}, "exactly one"),
        ("__import__(target)", {99: ["peer"]}, "exactly one"),
        ("__import__(a); __import__(b)", {1: ["peer"]}, "exactly one"),
        ('__import__("peer")', {1: ["peer"]}, "stale declaration"),
        ("__import__(target)", {1: []}, "nonempty"),
        ("__import__(target)", {1: ["peer", "peer"]}, "unique"),
        ("__import__(target)", {1: ["not-a-module"]}, "invalid or unresolved"),
        ("__import__(target)", {1: ["missing"]}, "invalid or unresolved"),
        ('__import__("peer", fromlist=members)', {}, "declare computed"),
    ],
)
def test_declarations_cannot_suppress_audit(
    source: str, lines: dict[int, list[str]], message: str
) -> None:
    issues = check({"entry": source, "peer": "pass"}, {"entry": lines})
    assert message in issues[0]


def test_unused_adapter_may_not_import_graphical_dependencies() -> None:
    assert "restricted to protonrun.gui" in check({"protonrun.launch": "import gi"})[0]
    assert check({"protonrun.gui": "from gi.repository import Gtk, Adw"}) == []


def test_unknown_application_layer_requires_policy() -> None:
    assert "unknown architecture layer" in check({"protonrun.unplanned": "pass"})[0]


def test_independent_entry_points_can_inject_adapters() -> None:
    modules = {
        "protonrun.cli": "from protonrun import launch",
        "protonrun.gui": "from gi.repository import Gtk\nfrom protonrun import launch",
        "protonrun.launch": "from protonrun import core",
        "protonrun.core": "pass",
    }
    assert check(modules) == []


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ('__import__("testpkg.missing")', "unresolved internal"),
        ('__import__("testpkg.other", **options)', "unsupported unpacked"),
        ("__import__(*args)", "unsupported unpacked"),
        ('from importlib import *\nimport_module("gi")', "wildcard imports"),
        ("from other import __package__", "shadowed dynamic import binding"),
    ],
)
def test_unresolved_import_forms_fail_closed(source: str, message: str) -> None:
    issues = check({"testpkg.module": source, "testpkg.other": "pass"})
    assert message in issues[0]


def test_prefix_and_launch_can_use_infrastructure_but_not_storage_adapter() -> None:
    modules = {
        "protonrun.prefixes.session": "import protonrun.infrastructure.files",
        "protonrun.infrastructure.files": "pass",
        "protonrun.launch.diagnostics": "import protonrun.infrastructure.files",
        "protonrun.storage.json_store": "import protonrun.infrastructure.files",
    }
    assert check(modules) == []
    modules["protonrun.launch.diagnostics"] = "import protonrun.storage.json_store"
    assert any("forbidden dependency" in issue for issue in check(modules))
