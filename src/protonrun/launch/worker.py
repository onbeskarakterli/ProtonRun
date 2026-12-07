"""Isolated Linux subreaper for one launch and its descendants."""

import base64
import ctypes
import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Thread
from typing import BinaryIO

PR_SET_CHILD_SUBREAPER = 36
RAW_LIMIT = 1024 * 1024


@dataclass
class Outcome:
    started: bool
    code: int | None
    cancelled: bool = False
    failure: str | None = None

    def wire(self, output: bytearray) -> dict[str, object]:
        return {
            "started": self.started,
            "code": self.code,
            "cancelled": self.cancelled,
            "failure": self.failure,
            "raw": base64.b64encode(output).decode("ascii"),
        }


def enable_subreaper() -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "Cannot supervise detached Wine descendants")


def drain(stream: BinaryIO, buffer: bytearray) -> None:
    with stream:
        while chunk := stream.read(65536):
            remaining = RAW_LIMIT - len(buffer)
            buffer.extend(chunk[:remaining])


def process_parent(entry: Path) -> int | None:
    try:
        # The command name may contain spaces or right parentheses.
        fields = (entry / "stat").read_bytes().rpartition(b")")[2].split()
        return int(fields[1])
    except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError, IndexError):
        return None


def signal_children(signum: int) -> None:
    # The optional /proc/.../children interface is absent on some kernels.
    # An unreaped direct child's PID cannot be reused during this walk.
    pid = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal() or process_parent(entry) != pid:
            continue
        try:
            os.kill(int(entry.name), signum)
        except ProcessLookupError:
            continue


def wait_for_family(process: subprocess.Popen[bytes], cancelled: Event) -> int:
    deadline = None
    while True:
        try:
            child, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            assert process.returncode is not None
            return process.returncode
        if child == process.pid:
            process.returncode = os.waitstatus_to_exitcode(status)
        if cancelled.is_set():
            if deadline is None:
                deadline = time.monotonic() + 2
            signal_children(signal.SIGTERM if time.monotonic() < deadline else signal.SIGKILL)
        if not child:
            time.sleep(0.02)


def supervise(
    arguments: list[str], directory: str, environment: dict[str, str], raw: bool
) -> tuple[Outcome, bytearray]:
    buffer = bytearray()
    cancelled = Event()
    signal.signal(signal.SIGTERM, lambda _number, _frame: cancelled.set())
    signal.signal(signal.SIGINT, lambda _number, _frame: cancelled.set())
    try:
        enable_subreaper()
        if cancelled.is_set():
            return Outcome(False, None, cancelled=True), buffer
        process = subprocess.Popen(
            arguments,
            cwd=directory,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if raw else subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            close_fds=True,
        )
    except OSError as error:
        return Outcome(
            False, None, failure=f"Backend or supervisor startup failed (errno {error.errno})"
        ), buffer
    reader = None
    if process.stdout is not None:
        reader = Thread(target=drain, args=(process.stdout, buffer))
        reader.start()
    code = wait_for_family(process, cancelled)
    if reader is not None:
        reader.join()
    return Outcome(True, code, cancelled.is_set()), buffer


def main() -> None:
    request = json.load(sys.stdin)
    outcome, buffer = supervise(
        request["arguments"],
        request["directory"],
        request["environment"],
        request["raw"],
    )
    print(json.dumps(outcome.wire(buffer)))


if __name__ == "__main__":
    main()
