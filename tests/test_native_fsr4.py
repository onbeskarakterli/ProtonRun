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
from protonrun.graphics import fsr4_manifest, fsr4_models
from protonrun.graphics.components import Components
from protonrun.graphics.display import Display
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.resolver import Host, report
from protonrun.graphics.vulkan import device_extensions, parse_summary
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
        + "class Session:\n"
        + "    def indicator(self):\n"
        + '        self.check_environment("PROTON_FSR4_INDICATOR", "fsr4hud")\n'
        + '        self.env["FSR_WATERMARK"] = "1"\n'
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
    write_signature(
        root / fsr4_models.WINE / "x86_64-unix/win32u.so",
        b"\x7fELF",
        b"FSR4_MODEL\0PROTON_FSR4_MODEL\0fp8\0int8\0int8_lite\0int8_rdna2\0",
    )
    markers = b"DXIL_SPIRV_CONFIG\0wmma_rdna3_workaround\0"
    write_signature(root / fsr4_models.WINE / "x86_64-windows/amdxc64.dll", b"MZ", markers)
    write_signature(root / fsr4_models.VKD3D, b"MZ", markers)
    return validate_installation(root)


def write_signature(path: Path, magic: bytes, markers: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(magic + b"\0" + markers)


@pytest.mark.parametrize("backend", list(Backend))
def test_native_request_reaches_child(
    native_proton: Installation, host: Host, tmp_path: Path, backend: Backend
) -> None:
    (tmp_path / "umu-run").touch(mode=0o700)
    (tmp_path / "steam.sh").touch()
    exe = Executable.identify(tmp_path / "game.exe")
    paths = PrefixPaths(tmp_path / "prefix", tmp_path / "prefix/pfx")
    environment = {"PATH": str(tmp_path) + os.pathsep + os.defpath}
    settings = model_settings("int8", backend=backend, fsr4_indicator="on")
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
    assert command.environment["FSR4_MODEL"] == "int8" and VARIABLE not in environment
    assert command.environment["PROTON_FSR4_INDICATOR"] == "1"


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
    profile = Profile(
        executable,
        LaunchOptions(graphics=model_settings("int8_rdna2", fsr4_indicator="on").graphics),
    )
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


def model_settings(model: str, *, backend: Backend = Backend.UMU, **options: str) -> LaunchSettings:
    entries = {"fsr4_upgrade": "on", "fsr4_model": model, **options}
    return LaunchSettings(backend=backend, graphics=GraphicsSettings(tuple(entries.items())))


def model_host(host: Host, architecture: str, vendor: str = "0x1002") -> Host:
    device = replace(
        host.vulkan.devices[0],
        vendor_id=vendor,
        cooperative_matrix=architecture != "RDNA 2",
        float16=True,
        float8_matrix=architecture == "RDNA 4",
        extensions=("VK_KHR_cooperative_matrix",),
    )
    gpu = Gpu("0000:03:00.0", vendor, device.device_id, None, "amdgpu", (), architecture)
    return replace(host, gpus=(gpu,), vulkan=replace(host.vulkan, devices=(device,)))


def test_inactive_models_and_indicator_are_retained_without_effect(
    native_proton: Installation, host: Host
) -> None:
    settings = model_settings("int8_lite", fsr4_upgrade="off", fsr4_indicator="on")
    result = plan({"FSR4_MODEL": "external"}, native_proton, settings, host)
    assert result.environment.entries == ()
    auto = plan({}, native_proton, model_settings("auto"), host)
    assert dict(auto.environment.entries) == {VARIABLE: "1"}


@pytest.mark.parametrize(
    ("architecture", "model", "emulation"),
    [
        ("RDNA 2", "int8_rdna2", False),
        ("RDNA 3", "int8", False),
        ("RDNA 3", "fp8", True),
        ("RDNA 4", "fp8", False),
    ],
)
def test_observed_model_path(
    native_proton: Installation, host: Host, architecture: str, model: str, emulation: bool
) -> None:
    observed = model_host(host, architecture)
    settings = model_settings(model)
    evidence = report(observed, native_proton, Backend.UMU, dict(settings.graphics.entries))
    result = dict(plan({}, native_proton, settings, observed).environment.entries)
    assert result["FSR4_MODEL"] == model
    assert (result.get(fsr4_models.DXIL) == fsr4_models.WORKAROUND) is emulation
    assert (evidence["fsr4_model_emulation"].state == State.SUPPORTED) is emulation
    assert evidence["fsr4_activation"].state == State.UNKNOWN


@pytest.mark.parametrize(
    ("architecture", "vendor", "model", "reason"),
    [
        ("RDNA 2", "0x1002", "fp8", "lacks native FP8"),
        ("RDNA 4", "0x1002", "int8", "prefers native FP8"),
        ("unknown", "0x10de", "fp8", "only apply to AMD"),
        ("unknown", "0x8086", "int8", "only apply to AMD"),
    ],
)
def test_demonstrably_incompatible_models(
    native_proton: Installation, host: Host, architecture: str, vendor: str, model: str, reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        plan({}, native_proton, model_settings(model), model_host(host, architecture, vendor))


def test_multi_gpu_selection_requires_unambiguous_rendering_identity(
    native_proton: Installation, host: Host
) -> None:
    amd = model_host(host, "RDNA 3")
    other = replace(amd.vulkan.devices[0], vendor_id="0x10de")
    observed = replace(amd, vulkan=replace(amd.vulkan, devices=(other, *amd.vulkan.devices)))
    model = model_settings("fp8")
    assert (
        report(observed, native_proton, Backend.UMU, dict(model.graphics.entries))[
            "fsr4_model_hardware"
        ].state
        == State.UNKNOWN
    )
    unknown = plan({}, native_proton, model, observed)
    assert fsr4_models.DXIL not in dict(unknown.environment.entries)
    selected = model_settings("fp8", gpu=amd.gpus[0].pci)
    result = plan({}, native_proton, selected, observed)
    assert dict(result.environment.entries)[fsr4_models.DXIL] == fsr4_models.WORKAROUND


def test_dxil_configuration_is_preserved_or_explicitly_conflicting(
    native_proton: Installation, host: Host
) -> None:
    observed = model_host(host, "RDNA 3")
    existing = {fsr4_models.DXIL: "private-value"}
    assert fsr4_models.DXIL not in dict(
        plan(existing, native_proton, model_settings("int8"), observed).environment.entries
    )
    with pytest.raises(ValueError, match="conflicts with DXIL_SPIRV_CONFIG") as error:
        plan(existing, native_proton, model_settings("fp8"), observed)
    assert "private-value" not in str(error.value)
    same = {fsr4_models.DXIL: fsr4_models.WORKAROUND}
    assert fsr4_models.DXIL not in dict(
        plan(same, native_proton, model_settings("fp8"), observed).environment.entries
    )


@pytest.mark.parametrize(
    ("version", "allowed"), [("4.1.1", False), ("4.1.2", True), ("5.0.0", True)]
)
def test_int8_lite_uses_observed_manifest_default(
    native_proton: Installation,
    host: Host,
    monkeypatch: pytest.MonkeyPatch,
    version: str,
    allowed: bool,
) -> None:
    entries = [
        {"version": version, "is_dev_file": False},
        {"version": "9.9.9", "is_dev_file": True},
    ]
    monkeypatch.setattr(fsr4_manifest, "lite_dll", lambda: fsr4_manifest.manifest_default(entries))
    args: tuple[dict[str, str], Installation, LaunchSettings, Host] = (
        {},
        native_proton,
        model_settings("int8_lite"),
        model_host(host, "RDNA 3"),
    )
    if not allowed:
        with pytest.raises(ValueError, match=r"INT8 Lite needs 4\.1\.2"):
            plan(*args)
    else:
        assert dict(plan(*args).environment.entries)["FSR4_MODEL"] == "int8_lite"


def test_missing_model_interface_preserves_base_upgrade(
    native_proton: Installation, host: Host
) -> None:
    (native_proton.root / fsr4_models.WINE / "x86_64-unix/win32u.so").unlink()
    result = plan({}, native_proton, model_settings("int8"), host)
    assert dict(result.environment.entries) == {VARIABLE: "1"}
    assert "unverified" in result.warnings[0]


def test_vulkan_feature_evidence_is_parsed_without_guessing(host: Host) -> None:
    device = host.vulkan.devices[0]
    detailed = """vendorID = 0x1002
deviceID = 0x744c
Device Extensions:
 VK_KHR_cooperative_matrix : extension revision 2
VkQueueFamilyProperties:
 cooperativeMatrix = true
 shaderFloat16 = true
 shaderFloat8CooperativeMatrix = false
"""
    result = device_extensions(device, detailed)
    assert (result.cooperative_matrix, result.float16, result.float8_matrix) == (True, True, False)


def test_indicator_environment_conflict_is_explicit(
    native_proton: Installation, host: Host
) -> None:
    settings = model_settings("auto", fsr4_indicator="on")
    with pytest.raises(
        ValueError, match="fsr4_indicator conflicts with environment variable FSR_WATERMARK"
    ):
        plan({"FSR_WATERMARK": "0"}, native_proton, settings, host)


@pytest.mark.parametrize("entries", [[], [{"version": "4.1.2", "is_dev_file": True}]])
def test_no_stable_manifest_dll_is_unavailable(entries: list[dict[str, object]]) -> None:
    assert fsr4_manifest.manifest_default(entries).state == State.UNAVAILABLE


def test_vkd3d_extension_override_preserves_int8_on_rdna4(
    native_proton: Installation, host: Host
) -> None:
    external = {"VKD3D_DISABLE_EXTENSIONS": "VK_EXT_shader_float8;other"}
    result = plan(external, native_proton, model_settings("int8"), model_host(host, "RDNA 4"))
    assert dict(result.environment.entries)["FSR4_MODEL"] == "int8"
