import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from protonrun.cli.graphics import plan
from protonrun.core.executables import Executable
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, Environment, LaunchOptions, LaunchSettings, Profile
from protonrun.graphics.components import Components
from protonrun.graphics.display import Display
from protonrun.graphics.resolver import Host, report
from protonrun.graphics.vulkan import parse_summary
from protonrun.launch import direct, umu
from protonrun.proton.discovery import validate_installation
from protonrun.storage.profiles import Profiles

ENABLED = GraphicsSettings((("fsr4_upgrade", "on"),))
VARIABLE = "PROTON_FSR4_UPGRADE"
VULKAN = """Vulkan Instance Version: 1.4.363
GPU0:
  vendorID = 0x1002
  deviceID = 0x744c
  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
  driverID = DRIVER_ID_MESA_RADV
"""


@pytest.fixture
def host() -> Host:
    unknown = Capability(State.UNKNOWN, "Fixture")
    return Host(
        (), parse_summary(VULKAN), Display("unknown", unknown, unknown, unknown), Components()
    )


@pytest.fixture
def native_proton(ge_proton_11_17: Path) -> Installation:
    root = ge_proton_11_17
    script = root / "proton"
    script.write_text(
        script.read_text()
        + "class Session:\n    pass\n"
        + 'g_session.check_environment("PROTON_FSR4_UPGRADE", "fsr4")\n'
        + "protonfixes.setup_upscalers(g_session.compat_config, g_session.env, base, prefix)\n"
    )
    fixes = root / "protonfixes"
    fixes.mkdir()
    (fixes / "__init__.py").write_text(
        "def setup_upscalers(config, env, base, prefix):\n"
        "    upscalers.setup_upscalers(config, env, base, prefix)\n"
    )
    (fixes / "upscalers.py").write_text(
        "def setup_upscalers(config, env, base, prefix):\n"
        '    version = get_version(env, "PROTON_FSR4_UPGRADE", "default")\n'
        '    setup_upscaler("amdxcffx64.dll", "fsr_40_drv", version)\n'
    )
    return validate_installation(root)


@pytest.mark.parametrize("backend", list(Backend))
def test_native_request_reaches_child(
    native_proton: Installation, host: Host, tmp_path: Path, backend: Backend
) -> None:
    (tmp_path / "umu-run").touch(mode=0o700)
    (tmp_path / "steam.sh").touch()
    exe = Executable.identify(tmp_path / "game.exe")
    paths = PrefixPaths(tmp_path / "prefix", tmp_path / "prefix/pfx")
    environment = {"PATH": str(tmp_path) + os.pathsep + os.defpath}
    settings = LaunchSettings(backend=backend, graphics=ENABLED)
    # The interface is independent of the version label.
    installation = replace(native_proton, version="Future build")
    graphics = plan(environment, installation, settings, host)
    if backend == Backend.UMU:
        command = umu.plan(
            exe, settings, installation, paths, environment, graphics=graphics.environment
        )
    else:
        command = direct.plan(
            exe, settings, installation, paths, environment, tmp_path, graphics=graphics.environment
        )
    assert command.environment[VARIABLE] == "1"
    assert not graphics.warnings
    assert "FSR4_MODEL" not in command.environment and VARIABLE not in environment


@pytest.mark.parametrize("value", [None, "off", "auto"])
def test_disabled_or_default_has_no_contribution(
    native_proton: Installation, host: Host, value: str | None
) -> None:
    graphics = GraphicsSettings((("fsr4_upgrade", value),)) if value else GraphicsSettings()
    result = plan({}, native_proton, LaunchSettings(graphics=graphics), host)
    assert not result.environment.entries and not result.warnings


@pytest.mark.parametrize("scenario", ["unsupported", "unknown", "software"])
def test_skips_unavailable_upgrade_without_blocking_launch(
    native_proton: Installation, host: Host, scenario: str
) -> None:
    status = State.UNAVAILABLE
    if scenario == "unsupported":
        native_proton.executable.write_text("class Session:\n    pass\n")
        status = State.UNSUPPORTED
    if scenario == "unknown":
        (native_proton.root / "protonfixes/upscalers.py").unlink()
        status = State.UNKNOWN
    if scenario == "software":
        host = replace(host, vulkan=parse_summary(VULKAN.replace("DISCRETE_GPU", "CPU")))
    result = plan({}, native_proton, LaunchSettings(graphics=ENABLED), host)
    assert not result.environment.entries
    assert result.warnings[0].startswith(f"FSR 4 upgrade skipped ({status})")


def test_reports_runtime_hardware_and_activation_separately(
    native_proton: Installation, host: Host
) -> None:
    evidence = report(host, native_proton, Backend.UMU)
    assert evidence["fsr4_runtime"].state == State.SUPPORTED
    assert evidence["fsr4_hardware"].state == State.UNKNOWN
    assert "AMD hardware" in evidence["fsr4_hardware"].reason
    assert evidence["fsr4_activation"].state == State.UNKNOWN
    partial = replace(native_proton, backends=frozenset({Backend.DIRECT}))
    assert report(host, partial, Backend.UMU)["fsr4_runtime"].state == State.UNSUPPORTED


@pytest.mark.parametrize(
    "key", [VARIABLE, "FSR4_MODEL", "WINE_UPSCALER_REPLACE", "PROTON_USE_OPTISCALER"]
)
@pytest.mark.parametrize("from_host", [True, False])
def test_conflicting_external_environment_is_reported_without_values(
    native_proton: Installation, host: Host, key: str, from_host: bool
) -> None:
    external = {key: "opaque-value"}
    settings = LaunchSettings(
        graphics=ENABLED, environment=Environment(() if from_host else tuple(external.items()))
    )
    with pytest.raises(
        ValueError, match=f"fsr4_upgrade conflicts with environment variable {key}"
    ) as error:
        plan(external if from_host else {}, native_proton, settings, host)
    assert "opaque-value" not in str(error.value)


def test_option_round_trips_in_a_profile(tmp_path: Path) -> None:
    path = tmp_path / "profiles.json"
    profiles = Profiles(path)
    executable = Executable.identify(tmp_path / "game.exe")
    profile = Profile(executable, LaunchOptions(graphics=ENABLED))
    profiles.save(profile)
    restored = Profiles(path).load(executable)
    assert restored == profile
    with pytest.raises(ValueError, match="fsr4_upgrade"):
        GraphicsSettings((("fsr4_upgrade", "int8"),))


def test_source_cli_plan_reports_upgrade_without_claiming_activation(
    native_proton: Installation, tmp_path: Path
) -> None:
    launcher = tmp_path / "umu-run"
    launcher.write_text("#!/bin/sh\nexit 23\n")
    launcher.chmod(0o700)
    game = tmp_path / "test.exe"
    game.touch()
    checkout = Path(__file__).resolve().parents[1]
    command = [
        sys.executable,
        "-S",
        "-m",
        "protonrun.cli",
        "launch",
        "--backend",
        "umu",
        "--isolated",
        "--plan",
        "--proton",
        str(native_proton.root),
        "--graphics",
        "fsr4_upgrade=on",
        str(game),
    ]
    output = subprocess.check_output(
        command,
        cwd=checkout,
        timeout=15,
        text=True,
        env={"HOME": str(tmp_path), "PYTHONPATH": str(checkout / "src"), "PATH": str(tmp_path)},
    )
    result = json.loads(output)
    assert result["graphics_environment_names"] == [VARIABLE]
    assert result["capabilities"]["fsr4_runtime"]["state"] == "supported"
    assert result["capabilities"]["fsr4_activation"]["state"] == "unknown"
    assert not Path(result["compatibility_root"]).exists()
