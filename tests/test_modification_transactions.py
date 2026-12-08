import os
from hashlib import sha256
from pathlib import Path
from stat import S_IMODE

import pytest

from protonrun.infrastructure.relative import open_directory
from protonrun.modifications import game_files, records, transactions
from protonrun.modifications.model import Change, Payload


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    game, state = tmp_path / "game", tmp_path / "state"
    game.mkdir()
    state.mkdir(mode=0o700)
    return game, state


def payload(path: str, data: bytes, *, replace: bool = False) -> Payload:
    return Payload(path, data, sha256(data).hexdigest(), replace_existing=replace)


def install(dirs: tuple[Path, Path], *items: Payload, version: str = "v1") -> None:
    plan = transactions.preview_install(*dirs, "example", version, items)
    result = transactions.install(*dirs, "example", version, items, approval=plan.approval)
    assert (result.action, result.files) == ("install", len(items))


def test_preview_creates_nothing_and_binds_authorization(dirs: tuple[Path, Path]) -> None:
    game, state = dirs
    items = (payload("effect.dll", b"synthetic"),)
    plan = transactions.preview_install(*dirs, "example", "v1", items)
    assert plan.changes[0].before is None and not tuple(state.iterdir())
    with pytest.raises(ValueError, match="Explicit approval"):
        transactions.install(*dirs, "example", "v2", items, approval=plan.approval)
    with pytest.raises(ValueError, match="Explicit approval"):
        transactions.install(
            *dirs, "example", "v1", (payload("effect.dll", b"changed"),), approval=plan.approval
        )
    assert not tuple(game.iterdir()) and not tuple(state.iterdir())


def test_preserve_original_through_update_and_rollback(dirs: tuple[Path, Path]) -> None:
    game, state = dirs
    original, unrelated = game / "effect.dll", game / "user-mod.ini"
    original.write_bytes(b"user-owned")
    original.chmod(0o640)
    modified = original.stat().st_mtime_ns
    unrelated.write_bytes(b"leave alone")
    with pytest.raises(ValueError, match="unowned"):
        install(dirs, payload("effect.dll", b"new"))
    install(dirs, payload("effect.dll", b"new", replace=True), payload("new.ini", b"v1"))
    install(dirs, payload("effect.dll", b"next"), version="v2")
    record = records.load(next(state.iterdir())).owned
    assert record["effect.dll"].version == "v2" and record["new.ini"].version == "v1"
    assert record["effect.dll"].installed.digest == sha256(b"next").hexdigest()
    assert record["effect.dll"].original is not None
    assert record["effect.dll"].original.digest == sha256(b"user-owned").hexdigest()
    plan = transactions.preview_rollback(*dirs, "example")
    transactions.rollback(*dirs, "example", approval=plan.approval)
    assert original.read_bytes() == b"user-owned"
    assert S_IMODE(original.stat().st_mode) == 0o640
    assert original.stat().st_mtime_ns == modified
    assert unrelated.read_bytes() == b"leave alone" and not (game / "new.ini").exists()


def test_owned_file_conflicts_with_other_provider_and_external_edits(
    dirs: tuple[Path, Path],
) -> None:
    game, _ = dirs
    install(dirs, payload("effect.dll", b"v1"))
    items = (payload("effect.dll", b"v2", replace=True),)
    with pytest.raises(ValueError, match="Ownership conflict"):
        transactions.preview_install(*dirs, "other", "v1", items)
    approved = transactions.preview_rollback(*dirs, "example")
    (game / "effect.dll").write_bytes(b"user update")
    with pytest.raises(ValueError, match="Ownership conflict"):
        install(dirs, *items)
    with pytest.raises(ValueError, match="identity changed"):
        transactions.rollback(*dirs, "example", approval=approved.approval)
    assert (game / "effect.dll").read_bytes() == b"user update"


def test_partial_failure_rolls_back_prior_operations(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    apply = game_files.apply_change

    def fail_second(root: int, stage: int, workspace: Path, change: Change) -> None:
        if change.path == "second.dll":
            raise OSError("injected write failure")
        apply(root, stage, workspace, change)

    monkeypatch.setattr(game_files, "apply_change", fail_second)
    with pytest.raises(ValueError, match="filesystem operation failed"):
        install(dirs, payload("first.dll", b"first"), payload("second.dll", b"second"))
    game, state = dirs
    assert not tuple(game.iterdir())
    assert records.load(next(state.iterdir())) == records.Record()


class Interrupted(BaseException):
    """Simulate termination after publishing one game file."""


def interrupt(dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    apply = game_files.apply_change

    def stop_after_first(root: int, stage: int, workspace: Path, change: Change) -> None:
        apply(root, stage, workspace, change)
        raise Interrupted

    with monkeypatch.context() as overrides:
        overrides.setattr(game_files, "apply_change", stop_after_first)
        with pytest.raises(Interrupted):
            install(dirs, payload("first.dll", b"first"), payload("second.dll", b"second"))


def test_interruption_requires_approved_explicit_recovery(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    game, _ = dirs
    interrupt(dirs, monkeypatch)
    assert (game / "first.dll").read_bytes() == b"first"
    with pytest.raises(ValueError, match="requires recovery"):
        transactions.preview_install(*dirs, "other", "v1", (payload("second.dll", b"new"),))
    plan = transactions.preview_recovery(*dirs)
    with pytest.raises(ValueError, match="Explicit approval"):
        transactions.recover(*dirs, approval="")
    assert transactions.recover(*dirs, approval=plan.approval).files == 1
    assert not tuple(game.iterdir())
    install(dirs, payload("first.dll", b"retry"))


def test_recovery_preserves_externally_changed_file(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    game, state = dirs
    interrupt(dirs, monkeypatch)
    target = game / "first.dll"
    target.write_bytes(b"user update")
    with pytest.raises(ValueError, match="conflicts with a changed file"):
        transactions.preview_recovery(*dirs)
    assert target.read_bytes() == b"user update"
    assert records.load(next(state.iterdir())).pending


def test_new_file_is_never_clobbered_by_publication(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    game, state = dirs
    rename = game_files.rename

    def race(source: int, name: str, target: int, destination: str, flags: int) -> None:
        if destination == "effect.dll":
            (game / destination).write_bytes(b"parallel edit")
        rename(source, name, target, destination, flags)

    monkeypatch.setattr(game_files, "rename", race)
    with pytest.raises(ValueError, match="changed file"):
        install(dirs, payload("effect.dll", b"planned"))
    assert (game / "effect.dll").read_bytes() == b"parallel edit"
    assert records.load(next(state.iterdir())).pending


def test_replacement_race_keeps_unexpected_bytes_for_manual_recovery(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    game, state = dirs
    path = game / "effect.dll"
    path.write_bytes(b"initial")
    rename = game_files.rename

    def race(source: int, name: str, target: int, destination: str, flags: int) -> None:
        if flags == game_files.EXCHANGE:
            path.write_bytes(b"parallel edit")
        rename(source, name, target, destination, flags)

    monkeypatch.setattr(game_files, "rename", race)
    with pytest.raises(ValueError, match="Preserved unexpected file"):
        install(dirs, payload("effect.dll", b"planned", replace=True))
    workspace = next(state.iterdir())
    assert next(workspace.glob("stage-*")).read_bytes() == b"parallel edit"
    assert records.load(workspace).pending


def test_game_root_lock_rejects_concurrent_modification(dirs: tuple[Path, Path]) -> None:
    game, _ = dirs
    plan = transactions.preview_install(*dirs, "example", "v1", (payload("test.dll", b"data"),))
    with open_directory(game, exclusive=True):
        with pytest.raises(ValueError, match="busy"):
            transactions.install(
                *dirs, "example", "v1", (payload("test.dll", b"data"),), approval=plan.approval
            )
    assert not tuple(game.iterdir())


def test_reject_symlinks_and_hardlinks(dirs: tuple[Path, Path], tmp_path: Path) -> None:
    game, _ = dirs
    target = tmp_path / "outside.dll"
    target.write_bytes(b"keep")
    (game / "escape").symlink_to(tmp_path, target_is_directory=True)
    (game / "linked.dll").symlink_to(target)
    os.link(target, game / "hard.dll")
    for name in ("escape/outside.dll", "linked.dll", "hard.dll"):
        with pytest.raises(ValueError):
            install(dirs, payload(name, b"unsafe", replace=True))
    assert target.read_bytes() == b"keep"


@pytest.mark.parametrize(
    "path", ["../oops", "a/../oops", "/absolute", "C:/absolute", "a\\b", "a//b"]
)
def test_reject_unsafe_payload_path(path: str) -> None:
    with pytest.raises(ValueError, match="Unsafe relative"):
        payload(path, b"data")


def test_transaction_checks_earlier_files_before_committing(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    game, state = dirs
    apply = game_files.apply_change

    def edit_previous(root: int, stage: int, workspace: Path, change: Change) -> None:
        apply(root, stage, workspace, change)
        if change.path == "second.dll":
            (game / "first.dll").write_bytes(b"external edit")

    monkeypatch.setattr(game_files, "apply_change", edit_previous)
    with pytest.raises(ValueError, match="conflicts with a changed file"):
        install(dirs, payload("first.dll", b"first"), payload("second.dll", b"second"))
    assert (game / "first.dll").read_bytes() == b"external edit"
    record = records.load(next(state.iterdir()))
    assert record.pending and not record.owned
