from pathlib import Path

import pytest

from protonrun.core.prefixes import PrefixPaths
from protonrun.prefixes.inspection import Layout, inspect


def make_wine(path: Path) -> None:
    (path / "drive_c").mkdir(parents=True)
    (path / "system.reg").touch()


@pytest.mark.parametrize(
    ("shape", "layout"),
    [
        (None, Layout.MISSING),
        ("empty", Layout.EMPTY),
        ("nested", Layout.NESTED),
        ("standalone", Layout.STANDALONE),
        ("link", Layout.SELF_LINK),
    ],
)
def test_prefix_layouts_are_inspected_without_writes(
    tmp_path: Path, shape: str | None, layout: Layout
) -> None:
    root = tmp_path / "prefix"
    if shape == "empty":
        root.mkdir()
    elif shape == "nested":
        make_wine(root / "pfx")
    elif shape:
        make_wine(root)
        if shape == "link":
            (root / "pfx").symlink_to(".")
    before = sorted(tmp_path.rglob("*"))
    result = inspect(PrefixPaths(root))
    assert result.layout == layout
    assert result.paths.compatibility_root == root
    assert sorted(tmp_path.rglob("*")) == before


def test_rejects_outside_pfx_link_and_mixed_layout(tmp_path: Path) -> None:
    root, other = tmp_path / "prefix", tmp_path / "outside"
    root.mkdir()
    make_wine(other)
    (root / "pfx").symlink_to(other)
    assert inspect(PrefixPaths(root)).layout == Layout.INVALID
    with pytest.raises(ValueError, match="symbolic link"):
        inspect(PrefixPaths(root, root / "pfx"))
    (root / "pfx").unlink()
    make_wine(root / "pfx")
    (root / "system.reg").touch()
    assert inspect(PrefixPaths(root)).layout == Layout.INVALID
