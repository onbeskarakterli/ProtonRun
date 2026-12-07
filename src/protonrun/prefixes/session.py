"""Authorize and lease prefix use without inferring ownership from paths."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixOwner, PrefixPaths
from protonrun.core.settings import Backend
from protonrun.infrastructure.files import locked
from protonrun.prefixes.backup import backup
from protonrun.prefixes.initialize import make_empty, make_nested_prefix
from protonrun.prefixes.inspection import Inspection, Layout, inspect, state_digest
from protonrun.prefixes.journal import (
    clear,
    publish_busy,
    publish_intent,
    require_idle,
    require_prepared,
)
from protonrun.prefixes.records import Binding, Record, claim, read_record, serialized, write_record


@dataclass(frozen=True)
class PrefixUse:
    requested: PrefixPaths
    owner: PrefixOwner
    installation: Installation
    backend: Backend
    managed_root: Path
    state: Path

    @property
    def binding(self) -> Binding:
        return Binding.selected(self.installation, self.backend)


@dataclass(frozen=True)
class Authorization:
    token: str
    adopt: bool = False


@dataclass
class Lease:
    files: tuple[Path, ...]
    descriptors: tuple[int, ...]
    prepared: Inspection

    def finished(self) -> None:
        """Clear the interruption indicator after the supervisor confirms quiescence."""
        clear(self.files)


def validate_locations(prefix: Inspection, use: PrefixUse) -> None:
    root = prefix.paths.compatibility_root
    assert root is not None
    state = use.state.resolve()
    installation = use.installation.root
    if state.is_relative_to(root) or root.is_relative_to(state):
        raise ValueError("Prefix location overlaps ProtonRun's ownership state")
    if root.is_relative_to(installation) or installation.is_relative_to(root):
        raise ValueError("Prefix location overlaps the selected Proton installation")
    if state.is_relative_to(installation):
        raise ValueError("Ownership state cannot be stored inside Proton")


def validate_layout(prefix: Inspection, use: PrefixUse) -> None:
    if prefix.layout == Layout.INVALID:
        raise ValueError("Invalid or ambiguous prefix layout; inspect the paths before launching")
    if use.backend == Backend.DIRECT:
        root = prefix.paths.compatibility_root
        if root is None or prefix.paths.wine_prefix != root / "pfx":
            raise ValueError("Direct Proton requires a compatibility root with a real nested pfx")
    if prefix.layout not in {Layout.EMPTY, Layout.MISSING}:
        if prefix.prefix_version != use.installation.prefix_version:
            raise ValueError(
                "Prefix schema compatibility is unknown; select its original Proton build"
            )


def token_for(use: PrefixUse, prefix: Inspection, digest: str, *, adopt: bool) -> str:
    action = "adopt-and-launch" if adopt else "launch"
    return sha256(
        serialized(
            [
                action,
                prefix.key,
                digest,
                use.binding.installation,
                use.binding.build,
                use.binding.backend,
            ]
        )
    ).hexdigest()


def preview(use: PrefixUse) -> tuple[Inspection, str | None, str | None]:
    prefix = inspect(use.requested)
    validate_locations(prefix, use)
    validate_layout(prefix, use)
    record = read_record(use.state, prefix)
    check_binding(use, record)
    if prefix.layout == Layout.MISSING or is_managed(record, prefix, use.owner):
        return prefix, None, None
    digest = state_digest(prefix)
    token = token_for(use, prefix, digest, adopt=False)
    adoption = (
        None
        if record is not None and record.managed
        else token_for(use, prefix, digest, adopt=True)
    )
    return prefix, token, adoption


def check_binding(use: PrefixUse, record: Record | None) -> None:
    if record is not None and record.binding != use.binding:
        raise ValueError(
            "Switching Proton installations, builds, or backends on this prefix is unverified"
        )


def is_managed(record: Record | None, prefix: Inspection, owner: PrefixOwner) -> bool:
    return (
        owner is PrefixOwner.MANAGED
        and record is not None
        and record.evidence(prefix).covers_managed(prefix.paths)
    )


@dataclass(frozen=True)
class Preparation:
    action: Literal["initialize", "managed", "external", "adopt"]
    digest: str | None = None
    record: Record | None = None


def plan(use: PrefixUse, prefix: Inspection, authorization: Authorization | None) -> Preparation:
    validate_locations(prefix, use)
    validate_layout(prefix, use)
    record = read_record(use.state, prefix)
    check_binding(use, record)
    if prefix.layout == Layout.MISSING:
        if authorization is not None or use.owner != PrefixOwner.MANAGED:
            raise ValueError("Missing prefix needs a fresh inspection and managed initialization")
        return Preparation("initialize")
    if is_managed(record, prefix, use.owner):
        if authorization is not None:
            raise ValueError("This prefix is already managed; request a fresh inspection")
        return Preparation("managed")
    return external_plan(use, prefix, record, authorization)


def external_plan(
    use: PrefixUse, prefix: Inspection, record: Record | None, authorization: Authorization | None
) -> Preparation:
    if authorization is None:
        raise ValueError(
            "External prefix may be modified by Proton; inspect and explicitly approve its use"
        )
    if authorization.adopt and record is not None and record.managed:
        raise ValueError("This prefix already has verified managed ownership")
    digest = state_digest(prefix)
    if authorization.token != token_for(use, prefix, digest, adopt=authorization.adopt):
        raise ValueError("Prefix approval is stale or scoped to a different operation")
    return Preparation("adopt" if authorization.adopt else "external", digest, record)


def materialize(use: PrefixUse, prefix: Inspection, preparation: Preparation) -> Inspection:
    if inspect(use.requested) != prefix:
        raise ValueError("Prefix changed before preparation")
    if preparation.digest is not None:
        backup(prefix, use.state / "backups", preparation.digest)
        if inspect(use.requested) != prefix or state_digest(prefix) != preparation.digest:
            raise ValueError("Prefix changed after inspection; request fresh approval")
    if preparation.action == "initialize":
        make_empty(prefix.paths, managed_root=use.managed_root)
    elif prefix.identity[1] == "missing":
        root = prefix.paths.compatibility_root
        assert root is not None
        make_nested_prefix(root)
    prepared = inspect(use.requested)
    check_identity(prefix, prepared)
    validate_layout(prepared, use)
    return prepared


def check_identity(prefix: Inspection, prepared: Inspection) -> None:
    if prepared.paths != prefix.paths or any(
        before != "missing" and before != after
        for before, after in zip(prefix.identity, prepared.identity, strict=True)
    ):
        raise ValueError("Prefix path identity changed during preparation")


def record_preparation(use: PrefixUse, prepared: Inspection, preparation: Preparation) -> None:
    if inspect(use.requested) != prepared:
        raise ValueError("Prepared prefix changed before ownership publication")
    if preparation.action in {"initialize", "adopt"}:
        write_record(use.state, prepared, claim(prepared, use.binding))
    elif preparation.action == "external" and preparation.record is None:
        write_record(use.state, prepared, Record(use.binding, False))


def physical_keys(prefix: Inspection) -> set[str]:
    return {
        "inode-" + "-".join(item.split(":")[:2]) for item in prefix.identity if item != "missing"
    }


def acquire_physical(stack: ExitStack, state: Path, keys: set[str]) -> tuple[int, ...]:
    try:
        return tuple(
            stack.enter_context(locked(state / key, blocking=False)) for key in sorted(keys)
        )
    except BlockingIOError:
        raise ValueError("Another ProtonRun operation is using this prefix") from None


def prepare_leased(
    stack: ExitStack, use: PrefixUse, observed: Inspection, authorization: Authorization | None
) -> Lease:
    resource = use.state / observed.key
    try:
        descriptor = stack.enter_context(locked(resource, blocking=False))
    except BlockingIOError:
        raise ValueError("Another ProtonRun operation is using this prefix") from None
    if inspect(use.requested) != observed:
        raise ValueError("Prefix changed between inspection and launch")
    physical = physical_keys(observed)
    descriptors = (descriptor, *acquire_physical(stack, use.state, physical))
    journals = (
        resource.with_suffix(".busy"),
        *(use.state / f"{key}.busy" for key in sorted(physical)),
    )
    require_idle(journals)
    preparation = plan(use, observed, authorization)
    pending = use.state / "preparation.pending"
    publish_intent(pending, observed, preparation.action, use.binding, preparation.digest)
    publish_busy(journals)
    prepared = materialize(use, observed, preparation)
    new_keys = physical_keys(prepared) - physical
    added = acquire_physical(stack, use.state, new_keys)
    new_journals = tuple(use.state / f"{key}.busy" for key in sorted(new_keys))
    require_idle(new_journals)
    publish_busy(new_journals)
    record_preparation(use, prepared, preparation)
    clear((pending,))
    return Lease(journals + new_journals, (*descriptors, *added), prepared)


@contextmanager
def acquire(
    use: PrefixUse, observed: Inspection, authorization: Authorization | None
) -> Iterator[Lease]:
    validate_locations(observed, use)
    with ExitStack() as stack:
        with locked(use.state / "preparation"):
            require_prepared(use.state / "preparation.pending")
            lease = prepare_leased(stack, use, observed, authorization)
        yield lease
