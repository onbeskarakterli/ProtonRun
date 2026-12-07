"""Start the isolated supervisor and propagate only confirmed outcomes."""

import json
import os
import signal
import subprocess
import sys
from tempfile import TemporaryFile
from threading import Event, Thread
from typing import BinaryIO

from protonrun.core.commands import Command
from protonrun.infrastructure.runtime import source_root
from protonrun.launch.protocol import RESPONSE_LIMIT, Result, decode


def read_response(stream: BinaryIO, buffer: bytearray) -> None:
    # Continue draining after the limit so the worker can finish its shutdown.
    try:
        with stream:
            while chunk := stream.read(65536):
                remaining = RESPONSE_LIMIT + 1 - len(buffer)
                buffer.extend(chunk[:remaining])
    except OSError:
        buffer.extend(b"\0")


def wait_for_worker(process: subprocess.Popen[bytes], cancel: Event) -> bytes:
    assert process.stdout is not None
    output = bytearray()
    reader = Thread(target=read_response, args=(process.stdout, output))
    reader.start()
    forwarded = False
    while True:
        try:
            process.wait(timeout=0.1)
            break
        except subprocess.TimeoutExpired:
            if cancel.is_set() and not forwarded:
                process.send_signal(signal.SIGTERM)
                forwarded = True
    reader.join()
    return bytes(output)


def worker_arguments() -> list[str]:
    root = source_root()
    if root is None:
        return [sys.executable, "-I", "-m", "protonrun.launch.worker"]

    bootstrap = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from protonrun.launch.worker import main; main()"
    )
    return [sys.executable, "-I", "-S", "-c", bootstrap, str(root)]


def spawn(request: bytes, lease_fds: tuple[int, ...]) -> subprocess.Popen[bytes]:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    with TemporaryFile() as stream:
        stream.write(request)
        stream.seek(0)
        # Deliver an early cancellation only after the worker installs handlers.
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
        try:
            return subprocess.Popen(
                worker_arguments(),
                stdin=stream,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                pass_fds=lease_fds,
                cwd="/",
                env=environment,
            )
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)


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
        process = spawn(request, lease_fds)
    except OSError as error:
        return Result(False, None, failure=f"Cannot start launch supervisor (errno {error.errno})")
    output = wait_for_worker(process, cancel)
    if process.returncode != 0:
        raise ValueError("Launch supervisor did not confirm shutdown; prefix lease requires review")
    try:
        return decode(output)
    except (ValueError, TypeError, RecursionError):
        raise ValueError(
            "Launch supervisor response was invalid; prefix lease requires review"
        ) from None
