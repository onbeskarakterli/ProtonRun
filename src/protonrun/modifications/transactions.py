"""Preview, authorize and recover provider-neutral game file transactions."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from protonrun.infrastructure.files import CommitUncertain, require_owned
from protonrun.infrastructure.relative import open_directory
from protonrun.modifications import game_files, records
from protonrun.modifications.model import (
    MAX_FILES,
    MAX_TOTAL_BYTES,
    Change,
    Identity,
    Owned,
    Payload,
    Plan,
    Result,
    identifier,
)


@dataclass(frozen=True)
class Game:
    directory: Path
    root: int
    key: str
    workspace: Path

    def verify(self) -> None:
        with open_directory(self.directory) as current:
            if game_key(current) != self.key:
                raise ValueError("Game directory changed during transaction")


def game_key(descriptor: int) -> str:
    info = os.fstat(descriptor)
    return f"{info.st_dev:x}-{info.st_ino:x}"


@contextmanager
def access(directory: Path, state: Path, *, exclusive: bool = False) -> Iterator[Game]:
    if state.is_relative_to(directory) or directory.is_relative_to(state):
        raise ValueError("Game files and modification records require separate directories")
    try:
        with open_directory(directory, exclusive=exclusive) as root, open_directory(state) as store:
            require_owned(Path("."), os.fstat(root), 0o022)
            require_owned(Path("."), os.fstat(store), 0o7077)
            key = game_key(root)
            workspace = records.private_workspace(state, key, create=False)
            yield Game(directory, root, key, workspace)
    except BlockingIOError:
        raise ValueError("Game directory is busy with another modification operation") from None
    except OSError:
        raise ValueError("Game modification filesystem operation failed") from None


def validate_payloads(payloads: tuple[Payload, ...]) -> None:
    if (
        not 0 < len(payloads) <= MAX_FILES
        or sum(len(item.data) for item in payloads) > MAX_TOTAL_BYTES
    ):
        raise ValueError("Modification payload exceeds operation limits")
    paths = {item.path.casefold() for item in payloads}
    if len(paths) != len(payloads) or any(
        path.startswith(other + "/") for path in paths for other in paths - {path}
    ):
        raise ValueError("Modification payload contains colliding paths")


def verify_ownership_path(path: str, owned: dict[str, Owned]) -> None:
    key = path.casefold()
    for stored in owned.keys() - {path}:
        other = stored.casefold()
        if key == other or key.startswith(other + "/") or other.startswith(key + "/"):
            raise ValueError(f"Ownership path collision for {path}")


def install_plan(game: Game, provider: str, version: str, payloads: tuple[Payload, ...]) -> Plan:
    identifier(provider)
    identifier(version)
    validate_payloads(payloads)
    record = current_record(game)
    owned = record.owned.copy()
    changes = []
    for item in sorted(payloads, key=lambda value: value.path):
        verify_ownership_path(item.path, owned)
        before = game_files.identity(game_files.entry(game.root, item.path))
        existing = owned.get(item.path)
        original = original_identity(provider, item, before, existing)
        owned[item.path] = Owned(provider, version, original, item.identity)
        changes.append(Change(item.path, before, item.identity))
    return Plan(
        str(game.directory),
        game.key,
        provider,
        version,
        "install",
        tuple(changes),
        tuple(sorted(owned.items())),
        record.revision,
    )


def original_identity(
    provider: str, item: Payload, before: Identity | None, existing: Owned | None
) -> Identity | None:
    if existing is not None:
        if existing.provider != provider or existing.installed != before:
            raise ValueError(f"Ownership conflict for {item.path}")
        return existing.original
    if before is not None and not item.replace_existing:
        raise ValueError(f"Existing unowned file requires explicit replacement: {item.path}")
    return before


def rollback_plan(game: Game, provider: str) -> Plan:
    identifier(provider)
    record = current_record(game)
    changes, remaining = [], {}
    for path, owned in sorted(record.owned.items()):
        if owned.provider != provider:
            remaining[path] = owned
            continue
        verify_entry(game, path, owned.installed)
        changes.append(Change(path, owned.installed, owned.original))
    if not changes:
        raise ValueError("No owned files to roll back for this provider")
    return Plan(
        str(game.directory),
        game.key,
        provider,
        "",
        "rollback",
        tuple(changes),
        tuple(remaining.items()),
        record.revision,
    )


def current_record(game: Game) -> records.Record:
    record = records.load(game.workspace)
    if record.pending:
        raise ValueError("Interrupted game modification requires recovery")
    return record


def preview_install(
    directory: Path, state: Path, provider: str, version: str, payloads: tuple[Payload, ...]
) -> Plan:
    with access(directory, state) as game:
        return install_plan(game, provider, version, payloads)


def preview_rollback(directory: Path, state: Path, provider: str) -> Plan:
    with access(directory, state) as game:
        return rollback_plan(game, provider)


def verify_entry(game: Game, path: str, expected: Identity | None) -> tuple[Identity, bytes] | None:
    item = game_files.entry(game.root, path)
    if game_files.identity(item) != expected:
        raise ValueError(f"Game file identity changed: {path}")
    return item


def authorize(plan: Plan, approval: str) -> None:
    if plan.approval != approval:
        raise ValueError("Explicit approval of the current game modification plan is required")


def install(
    directory: Path,
    state: Path,
    provider: str,
    version: str,
    payloads: tuple[Payload, ...],
    *,
    approval: str,
) -> Result:
    with access(directory, state, exclusive=True) as game:
        plan = install_plan(game, provider, version, payloads)
        authorize(plan, approval)
        return execute(game, plan, {item.path: item.data for item in payloads})


def rollback(directory: Path, state: Path, provider: str, *, approval: str) -> Result:
    with access(directory, state, exclusive=True) as game:
        plan = rollback_plan(game, provider)
        authorize(plan, approval)
        return execute(game, plan, {})


def prepare(game: Game, plan: Plan, payloads: dict[str, bytes]) -> None:
    for change in plan.changes:
        if item := verify_entry(game, change.path, change.before):
            records.save_content(game.workspace, *item)
        if change.after is not None:
            if change.path in payloads:
                records.save_content(game.workspace, change.after, payloads[change.path])
            else:
                records.content(game.workspace, change.after)


def execute(game: Game, plan: Plan, payloads: dict[str, bytes]) -> Result:
    workspace = records.private_workspace(game.workspace.parent, game.key, create=True)
    with open_directory(workspace) as stage:
        require_owned(Path("."), os.fstat(stage), 0o7077)
        if os.fstat(stage).st_dev != os.fstat(game.root).st_dev:
            raise ValueError("Modification staging and game files must share a filesystem")
        prepare(game, plan, payloads)
        previous = records.load(workspace)
        pending = records.Record(previous.owned, plan.changes)
        records.publish(workspace, pending)
        try:
            for change in plan.changes:
                game.verify()
                game_files.apply_change(game.root, stage, workspace, change)
            game.verify()
            for change in plan.changes:
                verify_entry(game, change.path, change.after)
            records.publish(workspace, records.Record(dict(plan.ownership)))
        except CommitUncertain:
            raise ValueError(
                "Transaction publication is uncertain; inspect modification state"
            ) from None
        except (OSError, ValueError):
            restore(game, stage, pending)
            raise
    return Result(plan.action, len(plan.changes))


def reversals(game: Game, pending: records.Record) -> tuple[Change, ...]:
    changes = []
    for change in reversed(pending.pending):
        current = game_files.identity(game_files.entry(game.root, change.path))
        if current == change.before:
            continue
        if current != change.after:
            raise ValueError(
                f"Interrupted transaction conflicts with a changed file: {change.path}"
            )
        if change.before is not None:
            records.content(game.workspace, change.before)
        changes.append(Change(change.path, change.after, change.before))
    return tuple(changes)


def restore(game: Game, stage: int, pending: records.Record) -> None:
    game_files.clean_staging(stage, pending.pending)
    for change in reversals(game, pending):
        game.verify()
        game_files.apply_change(game.root, stage, game.workspace, change)
    game.verify()
    for change in pending.pending:
        verify_entry(game, change.path, change.before)
    records.publish(game.workspace, records.Record(pending.owned))


def recover(directory: Path, state: Path, *, approval: str) -> Result:
    with access(directory, state, exclusive=True) as game:
        record = records.load(game.workspace)
        plan = recovery_plan(game, record)
        authorize(plan, approval)
        with open_directory(game.workspace) as stage:
            require_owned(Path("."), os.fstat(stage), 0o7077)
            restore(game, stage, record)
        return Result("recover", len(plan.changes))


def recovery_plan(game: Game, record: records.Record) -> Plan:
    if not record.pending:
        raise ValueError("No interrupted modification to recover")
    with open_directory(game.workspace) as stage:
        for change in record.pending:
            game_files.verify_stage(stage, change)
    return Plan(
        str(game.directory),
        game.key,
        "",
        "",
        "recover",
        reversals(game, record),
        tuple(sorted(record.owned.items())),
        record.revision,
    )


def preview_recovery(directory: Path, state: Path) -> Plan:
    with access(directory, state) as game:
        return recovery_plan(game, records.load(game.workspace))
