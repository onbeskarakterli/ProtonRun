import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Event

import pytest

from protonrun.core.commands import Command
from protonrun.infrastructure.files import locked
from protonrun.launch.process import execute
from protonrun.launch.protocol import RAW_LIMIT
from protonrun.launch.worker import drain, supervise


def command(source: str, root: Path) -> Command:
    return Command((sys.executable, "-c", source), root, dict(os.environ))


def wait_for_file(path: Path) -> None:
    deadline = time.monotonic() + 5
    while not path.exists():
        if time.monotonic() > deadline:
            pytest.fail(f"Process did not create its fixture marker: {path.name}")
        time.sleep(0.01)


def test_worker_keeps_lease_until_detached_descendants_exit(tmp_path: Path) -> None:
    ready, finished = tmp_path / "ready", tmp_path / "finished"
    script = (
        "import time; from pathlib import Path; "
        f"Path({str(ready)!r}).touch(); time.sleep(0.35); Path({str(finished)!r}).touch()"
    )
    launcher = (
        "import subprocess, sys; "
        f"subprocess.Popen([sys.executable, '-c', {script!r}], start_new_session=True)"
    )
    lock_path = tmp_path / "lease"
    with ThreadPoolExecutor(max_workers=1) as pool:
        with locked(lock_path) as descriptor:
            future = pool.submit(execute, command(launcher, tmp_path), (descriptor,), Event())
            wait_for_file(ready)
        assert not future.done()
        with pytest.raises(BlockingIOError), locked(lock_path, blocking=False):
            pytest.fail("The lease was released while a detached child was active")
        assert future.result(timeout=5).successful
        assert finished.exists()


def test_cancel_reaps_detached_children_without_signalling_an_unrelated_process(
    tmp_path: Path,
) -> None:
    child_script = "import os,time; from pathlib import Path; Path('child').write_text(str(os.getpid())); time.sleep(10)"
    launcher = (
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child_script!r}], start_new_session=True); "
        "time.sleep(10)"
    )
    unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
    cancel = Event()
    try:
        with ThreadPoolExecutor(max_workers=1) as pool, locked(tmp_path / "lease") as fd:
            future = pool.submit(execute, command(launcher, tmp_path), (fd,), cancel)
            wait_for_file(tmp_path / "child")
            cancel.set()
            result = future.result(timeout=5)
        assert result.started and result.cancelled and not result.successful
        assert not Path(f"/proc/{(tmp_path / 'child').read_text()}").exists()
        assert unrelated.poll() is None
    finally:
        unrelated.terminate()
        unrelated.wait(timeout=5)


def test_worker_exit_codes_start_errors_and_output_cap(tmp_path: Path) -> None:
    with locked(tmp_path / "lease") as fd:
        script = "import sys; sys.stdout.buffer.write(b'x' * 1500000); sys.exit(7)"
        failure = execute(command(script, tmp_path), (fd,), Event(), raw=True)
        assert failure.started and failure.code == 7 and not failure.successful
        assert failure.raw == b"x" * RAW_LIMIT
        missing = Command((str(tmp_path / "missing"),), tmp_path, {})
        result = execute(missing, (fd,), Event())
        assert not result.started and result.failure is not None
        cancel = Event()
        cancel.set()
        assert execute(missing, (fd,), cancel).cancelled


def test_output_reader_drains_after_its_capture_limit() -> None:
    stream = BytesIO(b"z" * (RAW_LIMIT + 10))
    buffer = bytearray()
    drain(stream, buffer)
    assert stream.closed and buffer == b"z" * RAW_LIMIT


def test_worker_reports_a_subreaper_startup_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable() -> None:
        raise OSError(1, "fixture disables subreaping")

    with monkeypatch.context() as patch:
        # Keep worker signal handlers local to the worker in production.
        patch.setattr("protonrun.launch.worker.signal.signal", lambda *_args: None)
        patch.setattr("protonrun.launch.worker.enable_subreaper", unavailable)
        outcome = supervise(["never invoked"], "/", {}, False)
    assert outcome.failure == "Backend or supervisor startup failed (errno 1)"
    assert not outcome.started and not outcome.wire()["raw"]


def test_worker_reports_backend_exit_and_raw_output(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import base64
    import json
    from io import StringIO

    from protonrun.launch.worker import main

    fake = command("print('only upstream output'); raise SystemExit(4)", tmp_path)
    request = {
        "arguments": fake.arguments,
        "directory": str(fake.directory),
        "environment": fake.environment,
        "raw": True,
    }
    # This fixture uses one direct child, so the parent test process does
    # not need to change its subreaper status or install signal handlers.
    monkeypatch.setattr("protonrun.launch.worker.enable_subreaper", lambda: None)
    monkeypatch.setattr("protonrun.launch.worker.signal.signal", lambda *_args: None)
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(request)))
    main()
    answer = json.loads(capsys.readouterr().out)
    assert answer["started"] and answer["code"] == 4 and answer["failure"] is None
    assert base64.b64decode(answer["raw"]) == b"only upstream output\n"


def test_stubborn_child_requires_sigkill(tmp_path: Path) -> None:
    import signal

    script = (
        "import signal,time; from pathlib import Path; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); Path('stubborn').touch(); time.sleep(20)"
    )
    requested = Event()
    with ThreadPoolExecutor(max_workers=1) as pool, locked(tmp_path / "lease") as descriptor:
        future = pool.submit(execute, command(script, tmp_path), (descriptor,), requested)
        wait_for_file(tmp_path / "stubborn")
        requested.set()
        result = future.result(timeout=7)
    assert result.started and result.cancelled and result.code == -signal.SIGKILL


def test_pending_startup_cancellation_prevents_backend_creation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import signal
    from typing import Any

    original = subprocess.Popen

    def delayed_worker(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        del args
        program = "import time; time.sleep(0.25); from protonrun.launch.worker import main; main()"
        worker = original([sys.executable, "-I", "-c", program], **kwargs)
        worker.send_signal(signal.SIGTERM)
        return worker

    monkeypatch.setattr("protonrun.launch.process.subprocess.Popen", delayed_worker)
    with locked(tmp_path / "lease") as descriptor:
        result = execute(
            command("from pathlib import Path; Path('started').touch()", tmp_path),
            (descriptor,),
            Event(),
        )
    assert result.cancelled and not result.started and result.code is None
    assert not (tmp_path / "started").exists()
