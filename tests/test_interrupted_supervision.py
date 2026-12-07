import subprocess
import sys
from pathlib import Path
from threading import Event

import pytest

from protonrun.core.commands import Command
from protonrun.core.prefixes import PrefixOwner, PrefixPaths
from protonrun.core.settings import Backend
from protonrun.launch import process
from protonrun.prefixes.session import PrefixUse, acquire, preview
from protonrun.proton.discovery import validate_installation


@pytest.mark.parametrize(
    ("stub", "message"),
    [
        ("import os, signal; os.kill(os.getpid(), signal.SIGKILL)", "did not confirm shutdown"),
        (
            'print(\'{"started":"yes","code":0,"cancelled":false,"failure":null,"raw":""}\')',
            "response was invalid",
        ),
    ],
)
def test_uncertain_supervisor_response_preserves_prefix_guards(
    tmp_path: Path,
    proton_tree: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub: str,
    message: str,
) -> None:
    managed = tmp_path / "managed"
    use = PrefixUse(
        PrefixPaths(managed / "shared"),
        PrefixOwner.MANAGED,
        validate_installation(proton_tree),
        Backend.UMU,
        managed,
        tmp_path / "state",
    )

    def broken_worker(_request: bytes, descriptors: tuple[int, ...]) -> subprocess.Popen[bytes]:
        return subprocess.Popen(
            [sys.executable, "-c", stub],
            stdout=subprocess.PIPE,
            pass_fds=descriptors,
        )

    monkeypatch.setattr(process, "spawn", broken_worker)
    with acquire(use, preview(use)[0], None) as lease:
        with pytest.raises(ValueError, match=message):
            process.execute(Command(("never executed",), tmp_path, {}), lease.descriptors, Event())
        assert all(path.is_file() for path in lease.files)
    with pytest.raises(ValueError, match="Unresolved interrupted launch"):
        with acquire(use, preview(use)[0], None):
            pytest.fail("Unconfirmed supervisor shutdown allowed a relaunch")
