"""Private per-launch diagnostics and bounded raw output retention."""

import json
import re
import time
from pathlib import Path
from uuid import uuid4

from protonrun.infrastructure.files import locked, replace_file, sync_directory
from protonrun.launch.protocol import Result

KEEP_LAUNCHES = 20
LOG_NAME = re.compile(r"(\d{19,}-[0-9a-f]{32})\.(json|raw)")


def prune(root: Path) -> None:
    groups: dict[str, list[Path]] = {}
    for entry in root.iterdir():
        match = LOG_NAME.fullmatch(entry.name)
        if match and not entry.is_symlink() and entry.is_file():
            groups.setdefault(match[1], []).append(entry)
    for name in sorted(groups, reverse=True)[KEEP_LAUNCHES:]:
        for entry in groups[name]:
            entry.unlink()
    sync_directory(root)


def save(root: Path, fields: dict[str, object], result: Result) -> Path:
    title = f"{time.time_ns()}-{uuid4().hex}"
    path = root / f"{title}.json"
    failure = result.failure
    if failure is None and not result.cancelled and result.code not in (0, None):
        failure = "Backend exited unsuccessfully; verify its runtime or inspect opt-in raw output"
    record = fields | {
        "process_created": result.started,
        "application_startup": "unverified",
        "exit_code": result.code,
        "cancelled": result.cancelled,
        "failure": failure,
        "status": "cancelled"
        if result.cancelled
        else "completed"
        if result.started
        else "startup-failed",
    }
    with locked(root / "retention"):
        if result.raw:
            replace_file(path.with_suffix(".raw"), result.raw)
        replace_file(path, (json.dumps(record, ensure_ascii=True, indent=2) + "\n").encode())
        prune(root)
    return path
