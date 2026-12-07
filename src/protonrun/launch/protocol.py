"""Bounded wire representation for one supervised launch result."""

import base64
import json
import re
import signal
from dataclasses import dataclass, field

RAW_LIMIT = 1024 * 1024
RESPONSE_LIMIT = 4 * ((RAW_LIMIT + 2) // 3) + 1024
FIELDS = {"started", "code", "cancelled", "failure", "raw"}
STARTUP_FAILURE = re.compile(r"Backend or supervisor startup failed \(errno (?:\d+|None)\)")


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

    def wire(self) -> dict[str, object]:
        return {
            "started": self.started,
            "code": self.code,
            "cancelled": self.cancelled,
            "failure": self.failure,
            "raw": base64.b64encode(self.raw).decode("ascii"),
        }


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate supervisor response field")
        result[key] = value
    return result


def decode(raw: bytes) -> Result:
    if len(raw) > RESPONSE_LIMIT:
        raise ValueError("Supervisor response exceeds its size limit")
    message = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(message, dict) or set(message) != FIELDS:
        raise ValueError("Supervisor response fields are invalid")
    started, cancelled = message["started"], message["cancelled"]
    code, failure, encoded = message["code"], message["failure"], message["raw"]
    if type(started) is not bool or type(cancelled) is not bool or not isinstance(encoded, str):
        raise ValueError("Supervisor response types are invalid")
    output = base64.b64decode(encoded, validate=True)
    if len(output) > RAW_LIMIT or base64.b64encode(output).decode("ascii") != encoded:
        raise ValueError("Supervisor raw output is invalid")
    if started:
        validate_exit(code, failure)
    else:
        validate_no_child(code, failure, cancelled, output)
    return Result(started, code, cancelled, failure, output)


def validate_exit(code: object, failure: object) -> None:
    if type(code) is not int or not -(signal.NSIG - 1) <= code <= 255 or failure is not None:
        raise ValueError("Supervisor process exit status is invalid")


def validate_no_child(code: object, failure: object, cancelled: bool, output: bytes) -> None:
    if code is not None or output:
        raise ValueError("A supervisor with no child cannot report process output or exit")
    if cancelled:
        if failure is not None:
            raise ValueError("A cancelled startup cannot also report a startup failure")
    elif not isinstance(failure, str) or not STARTUP_FAILURE.fullmatch(failure):
        raise ValueError("Supervisor startup failure is invalid")
