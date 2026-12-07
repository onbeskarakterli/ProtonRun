"""Durable guards for preparation and supervised execution."""

from dataclasses import asdict
from pathlib import Path

from protonrun.infrastructure.files import read_file, replace_file, sync_directory
from protonrun.prefixes.inspection import Inspection
from protonrun.prefixes.records import Binding, serialized


def require_idle(journals: tuple[Path, ...]) -> None:
    for journal in journals:
        if read_file(journal) is not None:
            raise ValueError(f"Unresolved interrupted launch; verify the prefix is idle: {journal}")


def require_prepared(pending: Path) -> None:
    if read_file(pending) is not None:
        raise ValueError(
            f"Unresolved prefix preparation; review the interrupted operation: {pending}"
        )


def publish_intent(
    pending: Path, prefix: Inspection, action: str, binding: Binding, digest: str | None
) -> None:
    replace_file(
        pending,
        serialized(
            {
                "action": action,
                "binding": asdict(binding),
                "approved_digest": digest,
                "compatibility_root": str(prefix.paths.compatibility_root),
                "wine_prefix": str(prefix.paths.wine_prefix),
                "identity": prefix.identity,
            }
        ),
    )


def publish_busy(journals: tuple[Path, ...]) -> None:
    for journal in journals:
        replace_file(journal, b"Launch supervision pending\n")


def clear(journals: tuple[Path, ...]) -> None:
    # Preserve the canonical path indicator until the inode indicators clear.
    for journal in reversed(journals):
        journal.unlink()
    sync_directory(journals[0].parent)
