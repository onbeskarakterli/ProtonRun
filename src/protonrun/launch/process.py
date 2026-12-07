"""Start the isolated supervisor and propagate its structured outcome."""

import base64
import json
import os
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from threading import Event

from protonrun.core.commands import Command


@dataclass(frozen=True)
class Result:
    started: bool
    code: int | None
    cancelled: bool = False
    failure: str | None = None
    raw: bytes = field(default=b"", repr=False)

    @property
    def successful(self) -> bool:
        return self.started and self.code == 0 and not self.cancelled and self.failure is None


def wait_for_worker(process: subprocess.Popen[bytes], request: bytes, cancel: Event) -> bytes:
    pending: bytes | None = request
    forwarded = False
    while True:
        try:
            output, _ = process.communicate(pending, timeout=0.1)
            return output
        except subprocess.TimeoutExpired:
            pending = None
            if cancel.is_set() and not forwarded:
                process.send_signal(signal.SIGTERM)
                forwarded = True


def execute(
    command: Command, lease_fds: tuple[int, ...], cancel: Event, *, raw: bool = False
) -> Result:
    if cancel.is_set():
        return Result(False, None, cancelled=True)
    request = json.dumps(
        {
            "arguments": command.arguments,
            "directory": str(command.directory),
            "environment": command.environment,
            "raw": raw,
        }
    ).encode()
    try:
        process = subprocess.Popen(
            [sys.executable, "-I", "-m", "protonrun.launch.worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            pass_fds=lease_fds,
            cwd="/",
            env={key: value for key, value in os.environ.items() if not key.startswith("PYTHON")},
        )
    except OSError as error:
        return Result(False, None, failure=f"Cannot start launch supervisor (errno {error.errno})")
    output = wait_for_worker(process, request, cancel)
    if process.returncode != 0:
        raise ValueError("Launch supervisor did not confirm shutdown; prefix lease requires review")
    try:
        response = json.loads(output)
        return Result(
            response["started"],
            response["code"],
            response["cancelled"],
            response["failure"],
            base64.b64decode(response["raw"], validate=True),
        )
    except (ValueError, KeyError, TypeError):
        raise ValueError(
            "Launch supervisor response was invalid; prefix lease requires review"
        ) from None
