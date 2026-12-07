import base64
import json
from pathlib import Path
from threading import Event

import pytest

from protonrun.core.commands import Command
from protonrun.launch import process
from protonrun.launch.protocol import RAW_LIMIT, RESPONSE_LIMIT, Result, decode


@pytest.mark.parametrize(
    "result",
    [
        Result(True, 0),
        Result(True, 255),
        Result(True, -9, True),
        Result(False, None, cancelled=True),
        Result(False, None, failure="Backend or supervisor startup failed (errno 2)"),
        Result(True, 4, raw=b"\xff"),
    ],
)
def test_protocol_accepts_consistent_wire_status(result: Result) -> None:
    assert decode(json.dumps(result.wire()).encode()) == result


@pytest.mark.parametrize(
    "change",
    [
        {"unexpected": True},
        {"started": "yes"},
        {"cancelled": 0},
        {"code": False},
        {"code": None},
        {"code": 256},
        {"code": -999},
        {"code": 0.0},
        {"failure": "unexpected backend failure"},
        {"raw": 0},
        {"raw": "==="},
        {"raw": "AB=="},
        {"started": False},
        {"started": False, "code": None},
        {"started": False, "code": None, "cancelled": True, "raw": "eA=="},
        {"started": False, "code": None, "failure": "secret from an invalid worker"},
        {
            "started": False,
            "code": None,
            "cancelled": True,
            "failure": "Backend or supervisor startup failed (errno 2)",
        },
    ],
)
def test_protocol_rejects_contradictory_types_and_values(change: dict[str, object]) -> None:
    response = Result(True, 0).wire() | change
    with pytest.raises(ValueError):
        decode(json.dumps(response).encode())


@pytest.mark.parametrize("raw", [b"", b"\xff", b"[]", b"{}", b'{"started":true,"started":false}'])
def test_protocol_rejects_malformed_and_incomplete_responses(raw: bytes) -> None:
    with pytest.raises(ValueError):
        decode(raw)


def test_protocol_bounds_encoded_and_decoded_output() -> None:
    with pytest.raises(ValueError, match="size limit"):
        decode(b" " * (RESPONSE_LIMIT + 1))
    response = Result(True, 0).wire() | {"raw": base64.b64encode(b"x" * (RAW_LIMIT + 1)).decode()}
    with pytest.raises(ValueError, match="raw output"):
        decode(json.dumps(response).encode())


def test_supervisor_creation_failure_confirms_no_backend_child(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(_request: bytes, _lease: tuple[int, ...]) -> None:
        raise OSError(2, "never log this exception text")

    monkeypatch.setattr(process, "spawn", fail)
    result = process.execute(Command(("unused",), tmp_path, {}), (), Event())
    assert result == Result(False, None, failure="Cannot start launch supervisor (errno 2)")


def test_response_reader_drains_oversize_stream_without_unbounded_buffer() -> None:
    from io import BytesIO

    data = BytesIO(b"x" * (RESPONSE_LIMIT + 50_000))
    buffered = bytearray()
    process.read_response(data, buffered)
    assert data.closed
    assert len(buffered) == RESPONSE_LIMIT + 1
    with pytest.raises(ValueError, match="size limit"):
        decode(bytes(buffered))
