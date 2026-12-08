from pathlib import Path
from shlex import quote

import pytest

from protonrun.core.graphics import State
from protonrun.graphics.components import components
from protonrun.graphics.gamescope import advanced_status

# The switch headings and value list match the help format of Gamescope 3.17.1.
HELP = """Usage: gamescope [options...] -- [command...]
  -w, --nested-width             game width
  -h, --nested-height            game height
  -S, --scaler                   upscaler type (auto, integer, fit, fill, stretch)
  -F, --filter                   upscaler filter (linear, nearest, fsr, nis, pixel, sgsr)
  -f, --fullscreen               make the window fullscreen
  --force-grab-cursor            always use relative mouse mode
"""


@pytest.mark.parametrize("release", ["3.12.0", "3.17.1", "4.1.0", None])
def test_one_help_probe_establishes_capabilities_independently_of_version(
    tmp_path: Path, release: str | None
) -> None:
    log = tmp_path / "calls"
    executable = tmp_path / "gamescope"
    banner = f"[gamescope] [Info] console: gamescope version {release}\n" if release else ""
    executable.write_text(
        f'#!/bin/sh\nprintf "%s\\n" "$1" >> {quote(str(log))}\nprintf "%s" {quote(banner + HELP)} >&2\n'
    )
    executable.chmod(0o700)
    result = components(str(tmp_path), versions=frozenset({"gamescope"}))
    assert log.read_text().splitlines() == ["--help"]
    assert result.gamescope_version == release
    assert (
        advanced_status(result.gamescope_options, "gamescope_filter", "pixel").state
        == State.SUPPORTED
    )
    assert advanced_status(result.gamescope_options, "gamescope_internal").state == State.SUPPORTED
    assert advanced_status(result.gamescope_options, "gamescope_output").state == State.UNSUPPORTED
    assert (
        advanced_status(result.gamescope_options, "gamescope_window", "fullscreen").state
        == State.SUPPORTED
    )
    assert (
        advanced_status(result.gamescope_options, "gamescope_window", "borderless").state
        == State.UNSUPPORTED
    )


def test_partial_or_failed_help_does_not_confirm_unadvertised_options(tmp_path: Path) -> None:
    executable = tmp_path / "gamescope"
    executable.write_text(
        "#!/bin/sh\nprintf '%s\\n' '  --filter    choice (linear, nearest)' '  --scaler   scaler type'\n"
    )
    executable.chmod(0o700)
    result = components(str(tmp_path), versions=True)
    assert (
        advanced_status(result.gamescope_options, "gamescope_filter", "fsr").state
        == State.UNSUPPORTED
    )
    assert (
        advanced_status(result.gamescope_options, "gamescope_filter", "nearest").state
        == State.SUPPORTED
    )
    assert (
        advanced_status(result.gamescope_options, "gamescope_scaler", "fit").state == State.UNKNOWN
    )
    executable.write_text(f"#!/bin/sh\nprintf '%s' {quote(HELP)}\nexit 1\n")
    failed = components(str(tmp_path), versions=True)
    assert failed.gamescope == str(executable)
    assert (
        advanced_status(failed.gamescope_options, "gamescope_filter", "nearest").state
        == State.UNKNOWN
    )
    assert (
        advanced_status(failed.gamescope_options, "gamescope_window", "windowed").state
        == State.SUPPORTED
    )
