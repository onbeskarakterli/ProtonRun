"""Authorize and lease prefix use without inferring ownership from paths."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixOwner, PrefixPaths
from protonrun.core.settings import Backend
from protonrun.infrastructure.files import locked, read_file, replace_file, sync_directory
from protonrun.prefixes.backup import backup
from protonrun.prefixes.initialize import make_empty, make_nested_prefix
from protonrun.prefixes.inspection import Inspection, Layout, inspect, state_digest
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
        for file in self.files:
            file.unlink()
        sync_directory(self.files[0].parent)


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


def initialize(use: PrefixUse, prefix: Inspection) -> Inspection:
    if use.owner != PrefixOwner.MANAGED:
        raise ValueError("A missing external prefix cannot be initialized")
    make_empty(prefix.paths, managed_root=use.managed_root)
    return inspect(prefix.paths)


def authorize_external(
    use: PrefixUse, prefix: Inspection, authorization: Authorization | None
) -> bool:
    if authorization is None:
        raise ValueError(
            "External prefix may be modified by Proton; inspect and explicitly approve its use"
        )
    digest = state_digest(prefix)
    if authorization.token != token_for(use, prefix, digest, adopt=authorization.adopt):
        raise ValueError("Prefix approval is stale or scoped to a different operation")
    backup(prefix, use.state / "backups", digest)
    if inspect(use.requested) != prefix or state_digest(prefix) != digest:
        raise ValueError("Prefix changed after inspection; request fresh approval")
    return authorization.adopt


def prepare(use: PrefixUse, prefix: Inspection, authorization: Authorization | None) -> None:
    validate_locations(prefix, use)
    validate_layout(prefix, use)
    record = read_record(use.state, prefix)
    check_binding(use, record)
    if prefix.layout == Layout.MISSING:
        if authorization is not None:
            raise ValueError("Previously inspected prefix disappeared; request fresh approval")
        initialized = initialize(use, prefix)
        write_record(use.state, initialized, claim(initialized, use.binding))
        return
    if is_managed(record, prefix, use.owner):
        if authorization is not None:
            raise ValueError("This prefix is already managed; request a fresh inspection")
        return
    prepare_external(use, prefix, record, authorization)


def prepare_external(
    use: PrefixUse, prefix: Inspection, record: Record | None, authorization: Authorization | None
) -> None:
    if record is not None and record.managed:
        if authorization is not None and authorization.adopt:
            raise ValueError("This prefix already has verified managed ownership")
        authorize_external(use, prefix, authorization)
        return
    adopted = authorize_external(use, prefix, authorization)
    if prefix.identity[1] == "missing":
        root = prefix.paths.compatibility_root
        assert root is not None
        make_nested_prefix(root)
        prefix = inspect(prefix.paths)
    updated = claim(prefix, use.binding) if adopted else Record(use.binding, False)
    write_record(use.state, prefix, updated)


def physical_keys(prefix: Inspection) -> set[str]:
    return {
        "inode-" + "-".join(item.split(":")[:2]) for item in prefix.identity if item != "missing"
    }


def acquire_physical(stack: ExitStack, state: Path, keys: set[str]) -> tuple[int, ...]:
    return tuple(stack.enter_context(locked(state / key, blocking=False)) for key in sorted(keys))


def require_idle(journals: tuple[Path, ...]) -> None:
    for journal in journals:
        if read_file(journal) is not None:
            raise ValueError(f"Unresolved interrupted launch; verify the prefix is idle: {journal}")


@contextmanager
def acquire(
    use: PrefixUse, observed: Inspection, authorization: Authorization | None
) -> Iterator[Lease]:
    validate_locations(observed, use)
    resource = use.state / observed.key
    with ExitStack() as stack:
        try:
            descriptor = stack.enter_context(locked(resource, blocking=False))
            current = inspect(use.requested)
            if current != observed:
                raise ValueError("Prefix changed between inspection and launch")
            physical = physical_keys(current)
            descriptors = (descriptor, *acquire_physical(stack, use.state, physical))
        except BlockingIOError:
            raise ValueError("Another ProtonRun operation is using this prefix") from None
        journals = (
            resource.with_suffix(".busy"),
            *(use.state / f"{key}.busy" for key in sorted(physical)),
        )
        require_idle(journals)
        prepare(use, current, authorization)
        prepared = inspect(use.requested)
        new_keys = physical_keys(prepared) - physical
        try:
            added = acquire_physical(stack, use.state, new_keys)
        except BlockingIOError:
            raise ValueError("Another ProtonRun operation acquired the prepared prefix") from None
        new_journals = tuple(use.state / f"{key}.busy" for key in sorted(new_keys))
        require_idle(new_journals)
        active = journals + new_journals
        for journal in active:
            replace_file(journal, b"Launch supervision pending\n")
        yield Lease(active, (*descriptors, *added), prepared)
