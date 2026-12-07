import shutil
from pathlib import Path

import pytest

from protonrun.core.settings import Backend, ProtonSelection
from protonrun.proton.discovery import discover, select, validate_installation
from protonrun.proton.locations import search_roots


def test_discovery_uses_metadata_deduplicates_and_sorts_numerically(
    tmp_path: Path, proton_tree: Path
) -> None:
    ge9 = tmp_path / "Version alphabetically last"
    shutil.copytree(proton_tree, ge9)
    (ge9 / "version").write_text("1760000000 GE-Proton9-99\n")
    alias = tmp_path / "alias"
    alias.symlink_to(proton_tree, target_is_directory=True)
    found = discover([alias, tmp_path, proton_tree])
    assert len(found) == 2
    assert select(found, ProtonSelection(), Backend.UMU).root == proton_tree
    assert select(found, ProtonSelection("GE-Proton9-99"), Backend.DIRECT).root == ge9
    assert select(found, ProtonSelection(str(ge9)), Backend.UMU).identity == str(ge9)


def test_discovery_rejects_malformed_and_reports_missing_or_ambiguous_pin(
    tmp_path: Path, proton_tree: Path
) -> None:
    other = tmp_path / "other"
    shutil.copytree(proton_tree, other)
    malformed = tmp_path / "malformed"
    shutil.copytree(proton_tree, malformed)
    (malformed / "version").write_text("this-is-not-a-version")
    items = discover([tmp_path])
    assert len(items) == 2
    for pin in ("GE-Proton11-17", "missing"):
        with pytest.raises(ValueError, match="missing or ambiguous"):
            select(items, ProtonSelection(pin), Backend.UMU)
    with pytest.raises(ValueError, match="version"):
        validate_installation(malformed)


def test_backend_support_depends_on_layout_and_manifest(proton_tree: Path) -> None:
    (proton_tree / "toolmanifest.vdf").unlink()
    direct = validate_installation(proton_tree)
    assert direct.backends == {Backend.DIRECT}
    with pytest.raises(ValueError, match="incompatible"):
        select([direct], ProtonSelection(direct.version), Backend.UMU)
    with pytest.raises(ValueError, match="No compatible"):
        select([direct], ProtonSelection(), Backend.UMU)
    (proton_tree / "steampipe_fixups.json").touch()
    assert not validate_installation(proton_tree).backends
    assert (proton_tree / "steampipe_fixups.json").read_bytes() == b""


def test_search_roots_include_conventional_user_and_steam_paths(tmp_path: Path) -> None:
    roots = search_roots(
        managed=tmp_path / "managed",
        xdg_data=tmp_path / "data",
        home=tmp_path / "home",
        configured=(tmp_path / "installed",),
    )
    assert roots[:3] == (tmp_path / "installed", tmp_path / "managed", tmp_path / "data/proton")
    assert tmp_path / "home/.steam/steam/compatibilitytools.d" in roots
    assert tmp_path / "data/Steam/steamapps/common" in roots


def test_discovers_unified_wow64_with_session_manifest(ge_proton_11_17: Path) -> None:
    installations = discover([ge_proton_11_17.parent])
    (installation,) = installations
    assert installation.root == ge_proton_11_17
    assert installation.version == "GE-Proton11-17"
    assert installation.prefix_version == "11.0-100"
    assert installation.backends == {Backend.UMU, Backend.DIRECT}


def test_discovers_separate_wow64_bin_directory(proton_tree: Path) -> None:
    (proton_tree / "files/bin/wine64").unlink()
    (proton_tree / "files/bin").rename(proton_tree / "files/bin-wow64")
    assert validate_installation(proton_tree).backends == {Backend.UMU, Backend.DIRECT}
    (proton_tree / "files/bin-wow64/wineserver").unlink()
    assert discover([proton_tree]) == ()


@pytest.mark.parametrize("part", ["bin/wine", "bin/wineserver", "lib/wine", "share/wine"])
def test_rejects_incomplete_unified_wow64(ge_proton_11_17: Path, part: str) -> None:
    component = ge_proton_11_17 / "files" / part
    if component.is_dir():
        component.rmdir()
        component.touch()
    else:
        component.chmod(0o600)
    assert discover([ge_proton_11_17]) == ()


def test_rejects_nonexecutable_legacy_wine64(ge_proton_11_17: Path) -> None:
    (ge_proton_11_17 / "files/bin/wine64").touch()
    assert discover([ge_proton_11_17]) == ()
