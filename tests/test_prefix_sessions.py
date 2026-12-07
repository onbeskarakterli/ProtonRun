from dataclasses import replace
from pathlib import Path

import pytest

from protonrun.core.prefixes import PrefixOwner, PrefixPaths
from protonrun.core.settings import Backend
from protonrun.prefixes.inspection import Layout, inspect
from protonrun.prefixes.records import read_record, record_path
from protonrun.prefixes.session import Authorization, PrefixUse, acquire, preview
from protonrun.proton.discovery import validate_installation


@pytest.fixture
def use(tmp_path: Path, proton_tree: Path) -> PrefixUse:
    managed = tmp_path / "managed"
    return PrefixUse(
        PrefixPaths(managed / "shared"),
        PrefixOwner.MANAGED,
        validate_installation(proton_tree),
        Backend.UMU,
        managed,
        tmp_path / "state/prefixes",
    )


def populate(use: PrefixUse) -> Path:
    root = use.requested.compatibility_root
    assert root is not None
    (root / "pfx/drive_c").mkdir(parents=True)
    (root / "pfx/system.reg").write_bytes(b"fixture registry")
    (root / "version").write_text(use.installation.prefix_version + "\n")
    save = root / "pfx/drive_c/save"
    save.write_bytes(b"original")
    (root / "pfx/drive_c/link").symlink_to("save")
    return save


def test_new_prefix_has_authenticated_ownership_and_alias_shares_lease(
    use: PrefixUse,
    tmp_path: Path,
) -> None:
    observed, token, _ = preview(use)
    assert observed.layout == Layout.MISSING and token is None
    assert not use.state.exists()
    with acquire(use, observed, None) as lease:
        current = inspect(use.requested)
        record = read_record(use.state, current)
        assert current.layout == Layout.EMPTY and record is not None
        assert record.evidence(current).covers_managed(current.paths)
        alias = tmp_path / "alias"
        assert current.paths.compatibility_root is not None
        alias.symlink_to(current.paths.compatibility_root)
        aliased = replace(use, requested=PrefixPaths(alias))
        assert preview(aliased)[0].key == current.key
        with pytest.raises(ValueError, match="Another ProtonRun"):
            with acquire(aliased, current, None):
                pytest.fail("A canonical alias bypassed the lock")
        lease.finished()
    assert preview(use)[1:] == (None, None)


def test_external_label_cannot_skip_backup_or_approval(use: PrefixUse) -> None:
    save = populate(use)
    observed, token, adoption = preview(use)
    assert token and adoption and token != adoption
    assert read_record(use.state, observed) is None
    with pytest.raises(ValueError, match="approve"):
        with acquire(use, observed, None):
            pytest.fail("Managed request was treated as verified")
    with pytest.raises(ValueError, match="different operation"):
        with acquire(use, observed, Authorization(token, adopt=True)):
            pytest.fail("Wrong operation was authorized")
    with acquire(use, observed, Authorization(token)) as lease:
        record = read_record(use.state, observed)
        assert record is not None and not record.managed
        (copy,) = (use.state / "backups").glob("*/prefix/pfx/drive_c")
        assert (copy / "save").read_bytes() == b"original"
        assert (copy / "link").readlink() == Path("save")
        lease.finished()
    assert save.read_bytes() == b"original"


def test_adoption_is_backed_up_and_stale_approval_is_rejected(use: PrefixUse) -> None:
    save = populate(use)
    observed, _, old = preview(use)
    assert old is not None
    save.write_bytes(b"changed")
    with pytest.raises(ValueError, match="stale"):
        with acquire(use, observed, Authorization(old, adopt=True)):
            pytest.fail("Stale approval was accepted")
    observed, _, fresh = preview(use)
    assert fresh is not None
    with acquire(use, observed, Authorization(fresh, adopt=True)) as lease:
        assert read_record(use.state, observed) is not None
        lease.finished()
    assert preview(use)[1:] == (None, None)
    assert save.read_bytes() == b"changed"


def test_interrupted_lease_and_changed_backend_are_blocked(use: PrefixUse) -> None:
    with acquire(use, preview(use)[0], None):
        pass
    observed = preview(use)[0]
    with pytest.raises(ValueError, match="Unresolved interrupted"):
        with acquire(use, observed, None):
            pytest.fail("Interrupted lease was ignored")
    changed = replace(use, backend=Backend.DIRECT)
    with pytest.raises(ValueError, match="Switching"):
        preview(changed)


def test_tampered_record_and_replaced_marker_are_rejected(use: PrefixUse) -> None:
    with acquire(use, preview(use)[0], None) as lease:
        lease.finished()
    observed = preview(use)[0]
    root = observed.paths.compatibility_root
    assert root is not None
    marker = root / ".protonrun-owner"
    original = marker.read_bytes()
    marker.write_bytes(b"copied-or-fabricated-token")
    with pytest.raises(ValueError, match="Unverified"):
        preview(use)
    marker.write_bytes(original)
    path = record_path(use.state, observed)
    path.write_bytes(path.read_bytes().replace(b'"managed":true', b'"managed":false'))
    with pytest.raises(ValueError, match="Unverified"):
        preview(use)


def test_incompatible_prefix_schema_does_not_change_data(use: PrefixUse) -> None:
    save = populate(use)
    (save.parents[2] / "version").write_text("different\n")
    with pytest.raises(ValueError, match="schema compatibility"):
        preview(use)
    assert save.read_bytes() == b"original"
    assert not use.state.exists()


def test_prefix_never_places_ownership_files_inside_an_external_prefix(use: PrefixUse) -> None:
    save = populate(use)
    root = use.requested.compatibility_root
    assert root is not None
    unsafe = replace(use, state=root / "unsafe")
    observed = inspect(use.requested)
    with pytest.raises(ValueError, match="overlaps"):
        with acquire(unsafe, observed, None):
            pytest.fail("State would have been written into the selected prefix")
    assert not unsafe.state.exists()
    assert save.read_bytes() == b"original"


def test_replaced_prefix_directory_does_not_inherit_the_old_record(use: PrefixUse) -> None:
    with acquire(use, preview(use)[0], None) as lease:
        lease.finished()
    root = use.requested.compatibility_root
    assert root is not None
    relocated = root.with_name("relocated")
    root.rename(relocated)
    root.mkdir()
    (root / "pfx").mkdir()
    with pytest.raises(ValueError, match="Unverified"):
        preview(use)
    assert (relocated / ".protonrun-owner").is_file()


def test_initialization_does_not_follow_replaced_parent_link(tmp_path: Path) -> None:
    from protonrun.prefixes.initialize import make_empty

    parent = tmp_path / "parent"
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    parent.symlink_to(unrelated)
    with pytest.raises(OSError):
        make_empty(PrefixPaths(parent / "prefix", parent / "prefix/pfx"), managed_root=tmp_path)
    assert not list(unrelated.iterdir())


def test_prefix_operation_respects_physical_directory_lock(use: PrefixUse) -> None:
    from protonrun.infrastructure.files import locked
    from protonrun.prefixes.session import physical_keys

    populate(use)
    observed, token, _ = preview(use)
    assert token is not None
    with locked(use.state / sorted(physical_keys(observed))[0]):
        with pytest.raises(ValueError, match="Another ProtonRun"):
            with acquire(use, observed, Authorization(token)):
                pytest.fail("The physical prefix lock was bypassed")
    assert not (use.state / "backups").exists()


def test_external_use_does_not_discard_previously_verified_ownership(use: PrefixUse) -> None:
    populate(use)
    observed, _, adoption = preview(use)
    assert adoption is not None
    with acquire(use, observed, Authorization(adoption, adopt=True)) as lease:
        lease.finished()
    external_request = replace(use, owner=PrefixOwner.EXTERNAL)
    observed, token, adoption = preview(external_request)
    assert token is not None and adoption is None
    with acquire(external_request, observed, Authorization(token)) as lease:
        lease.finished()
    record = read_record(use.state, observed)
    assert record is not None and record.managed


@pytest.mark.parametrize("interrupt", ["directory", "marker", "adoption"])
def test_failed_preparation_keeps_durable_intent_and_refuses_retry(
    use: PrefixUse, monkeypatch: pytest.MonkeyPatch, interrupt: str
) -> None:
    from protonrun.prefixes import session

    authorization = None
    if interrupt == "adoption":
        populate(use)
        token = preview(use)[2]
        assert token is not None
        authorization = Authorization(token, adopt=True)
    observed = preview(use)[0]

    def abort_initialization(paths: PrefixPaths, *, managed_root: Path) -> None:
        assert paths.compatibility_root is not None
        assert (use.state / "preparation.pending").is_file()
        paths.compatibility_root.mkdir(parents=True)
        raise OSError("interrupted after directory creation")

    def abort_publication(_root: Path, _prefix: object, _record: object) -> None:
        assert (use.state / "preparation.pending").is_file()
        raise OSError("interrupted after ownership marker")

    if interrupt == "directory":
        monkeypatch.setattr(session, "make_empty", abort_initialization)
    else:
        monkeypatch.setattr(session, "write_record", abort_publication)
    with pytest.raises(OSError, match="interrupted after"):
        with acquire(use, observed, authorization):
            pytest.fail("Incomplete preparation must not launch")
    pending = use.state / "preparation.pending"
    assert pending.is_file()
    assert list(use.state.glob("*.busy"))
    if interrupt == "adoption":
        assert list((use.state / "backups").glob("*/prefix/pfx/drive_c/save"))
    with pytest.raises(ValueError, match="Unresolved prefix preparation"):
        with acquire(use, inspect(use.requested), authorization):
            pytest.fail("Interrupted preparation was retried")


def test_late_inode_contention_preserves_intent_before_ownership_claim(
    use: PrefixUse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import ExitStack

    from protonrun.infrastructure.files import locked
    from protonrun.prefixes import session
    from protonrun.prefixes.inspection import Inspection

    materialize = session.materialize
    with ExitStack() as contender:

        def contend(*args: object) -> Inspection:
            prepared = materialize(use, observed, session.Preparation("initialize"))
            key = sorted(session.physical_keys(prepared))[0]
            contender.enter_context(locked(use.state / key))
            return prepared

        observed = preview(use)[0]
        monkeypatch.setattr(session, "materialize", contend)
        with pytest.raises(ValueError, match="Another ProtonRun"):
            with acquire(use, observed, None):
                pytest.fail("Late contention was ignored")
    root = use.requested.compatibility_root
    assert root is not None
    assert root.is_dir() and not (root / ".protonrun-owner").exists()
    assert (use.state / "preparation.pending").is_file()


def test_partial_busy_publication_blocks_preparation_without_prefix_mutation(
    use: PrefixUse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from protonrun.infrastructure.files import replace_file
    from protonrun.prefixes import journal

    save = populate(use)
    observed, approved, _ = preview(use)
    assert approved is not None

    def fail_inode(path: Path, value: bytes) -> None:
        if path.name.startswith("inode-"):
            raise OSError("interrupted journal write")
        replace_file(path, value)

    monkeypatch.setattr(journal, "replace_file", fail_inode)
    with pytest.raises(OSError, match="journal write"):
        with acquire(use, observed, Authorization(approved)):
            pytest.fail("Incomplete lease publication must not launch")
    assert (use.state / "preparation.pending").is_file()
    assert (use.state / f"{observed.key}.busy").is_file()
    assert save.read_bytes() == b"original"
    assert not (use.state / "backups").exists()


def test_failed_indicator_cleanup_leaves_canonical_lease_guard(
    use: PrefixUse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unlink = Path.unlink

    def fail_inode(path: Path, missing_ok: bool = False) -> None:
        if path.name.startswith("inode-") and path.suffix == ".busy":
            raise OSError("fixture refuses journal removal")
        unlink(path, missing_ok=missing_ok)

    with acquire(use, preview(use)[0], None) as lease:
        monkeypatch.setattr(Path, "unlink", fail_inode)
        with pytest.raises(OSError, match="journal removal"):
            lease.finished()
        assert lease.files[0].is_file()
    with pytest.raises(ValueError, match="Unresolved interrupted launch"):
        with acquire(use, preview(use)[0], None):
            pytest.fail("Failed cleanup allowed another launch")


def test_backup_failure_prevents_adoption_and_preserves_user_bytes(
    use: PrefixUse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from protonrun.prefixes import session

    save = populate(use)
    observed, _, consent = preview(use)
    assert consent is not None

    def disk_full(_prefix: object, _path: Path, _digest: str) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(session, "backup", disk_full)
    with pytest.raises(OSError, match="disk full"):
        with acquire(use, observed, Authorization(consent, adopt=True)):
            pytest.fail("A failed backup allowed adoption")
    root = use.requested.compatibility_root
    assert root is not None
    assert read_record(use.state, observed) is None
    assert not (root / ".protonrun-owner").exists()
    assert save.read_bytes() == b"original"


def test_completed_backup_survives_failure_after_lease_acquisition(use: PrefixUse) -> None:
    save = populate(use)
    observed, token, _ = preview(use)
    assert token is not None
    with pytest.raises(OSError, match="fixture launch failed"):
        with acquire(use, observed, Authorization(token)):
            raise OSError("fixture launch failed")
    (backed_up,) = (use.state / "backups").glob("*/prefix/pfx/drive_c/save")
    assert backed_up.read_bytes() == save.read_bytes() == b"original"
    assert (use.state / f"{observed.key}.busy").is_file()
