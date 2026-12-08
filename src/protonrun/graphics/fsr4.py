"""Native Proton FSR 4 request and read-only capability evidence."""

import re
from collections.abc import Mapping

from protonrun.core.graphics import Capability, State
from protonrun.core.installations import Installation
from protonrun.core.settings import Backend
from protonrun.graphics import fsr4_models
from protonrun.graphics.contracts import entry_point
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.vulkan import PhysicalDevice, Vulkan

OPTION = "fsr4_upgrade"
VARIABLE = "PROTON_FSR4_UPGRADE"
CONFLICTS = {
    VARIABLE,
    "PROTON_FSR4_RDNA3_UPGRADE",
    "PROTON_FSR3_UPGRADE",
    "PROTON_FFX3_UPGRADE",
    "PROTON_FFX4_UPGRADE",
    "PROTON_USE_OPTISCALER",
    "PROTONFIXES_DISABLE_UPSCALERS",
    "FSR4_UPGRADE",
    "FSR4_MODEL",
    "PROTON_FSR4_MODEL",
    "WINE_UPSCALER_REPLACE",
    "WINE_OPTISCALER_NAME",
    "WINEDLLOVERRIDES",
}
HANDLER = re.compile(
    rb"""^[ \t]*\w+\.check_environment\(\s*["']PROTON_FSR4_UPGRADE["']\s*,\s*["']fsr4["']\s*\)""",
    re.M,
)
DISPATCH = re.compile(rb"^[ \t]*protonfixes\.setup_upscalers\(", re.M)
DELEGATE = re.compile(rb"^[ \t]*upscalers\.setup_upscalers\(", re.M)
SETUP = re.compile(rb"^def setup_upscalers\(", re.M)


def runtime(installation: Installation, backend: Backend) -> Capability:
    if backend not in installation.backends:
        return Capability(
            State.UNSUPPORTED, f"The selected Proton build cannot run through {backend}"
        )
    source = entry_point(installation.executable)
    if HANDLER.search(source) and DISPATCH.search(source) and protonfixes_support(installation):
        return Capability(State.SUPPORTED, "Installed Proton and ProtonFixes expose native FSR 4")
    if (
        b"class Session:" in source
        and VARIABLE.encode() not in source
        and not DISPATCH.search(source)
    ):
        return Capability(State.UNSUPPORTED, "Selected Proton script has no native FSR 4 interface")
    return Capability(
        State.UNKNOWN,
        "Native FSR 4 interface unverified; select a Proton build with the reviewed ProtonFixes interface",
    )


def protonfixes_support(installation: Installation) -> bool:
    fixes = installation.root / "protonfixes"
    adapter = entry_point(fixes / "__init__.py")
    implementation = entry_point(fixes / "upscalers.py")
    return bool(
        DELEGATE.search(adapter)
        and SETUP.search(implementation)
        and all(
            marker in implementation
            for marker in (b"PROTON_FSR4_UPGRADE", b"fsr_40_drv", b"amdxcffx64.dll")
        )
    )


def hardware(vulkan: Vulkan, devices: tuple[PhysicalDevice, ...], *, selected: bool) -> Capability:
    if not selected and vulkan.hardware.state == State.UNAVAILABLE:
        return vulkan.hardware
    if any(
        device.acceleration == "hardware" and device.vendor_id == "0x1002" for device in devices
    ):
        return Capability(
            State.UNKNOWN,
            "AMD hardware Vulkan observed; the upstream default model, driver and title still need validation",
        )
    return Capability(
        State.UNKNOWN,
        "No matching AMD hardware Vulkan device observed; verify the rendering GPU and driver in the game runtime",
    )


def decisions(
    installation: Installation,
    backend: Backend,
    vulkan: Vulkan,
    gpus: tuple[Gpu, ...],
    devices: tuple[PhysicalDevice, ...],
    options: Mapping[str, str],
    disabled_extensions: str,
) -> dict[str, Capability]:
    support = runtime(installation, backend)
    gpu = hardware(vulkan, devices, selected="gpu" in options)
    return fsr4_models.decisions(
        installation, gpus, devices, options, support, disabled_extensions
    ) | {
        OPTION: gpu
        if support.state == State.SUPPORTED and gpu.state == State.UNAVAILABLE
        else support,
        "fsr4_runtime": support,
        "fsr4_hardware": gpu,
        "fsr4_activation": Capability(
            State.UNKNOWN, "Inspect the in-game FSR watermark while FSR upscaling is active"
        ),
    }


def contribution(
    status: dict[str, Capability], options: dict[str, str], occupied: set[str], dxil: str | None
) -> tuple[dict[str, str], tuple[str, ...]]:
    upgrade = options.pop(OPTION, None)
    model = options.pop(fsr4_models.MODEL, None)
    indicator = options.pop(fsr4_models.INDICATOR, None)
    if upgrade != "on":
        return {}, ()
    request = status[OPTION]
    if request.state != State.SUPPORTED:
        return {}, (f"FSR 4 upgrade skipped ({request.state.value}): {request.reason}",)
    values, warnings = fsr4_models.environment(status, model, occupied, dxil)
    if indicator == "on":
        if status[fsr4_models.INDICATOR].state == State.SUPPORTED:
            values["PROTON_FSR4_INDICATOR"] = "1"
        else:
            warnings.append(status[fsr4_models.INDICATOR].reason)
    return {VARIABLE: "1"} | values, tuple(warnings)
