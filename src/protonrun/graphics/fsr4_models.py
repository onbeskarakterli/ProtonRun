"""Model and emulation capabilities for GE's native FSR 4 interface."""

import re
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from protonrun.core.graphics import Capability, State
from protonrun.core.installations import Installation
from protonrun.graphics import fsr4_manifest
from protonrun.graphics.contracts import entry_point
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.selection import matches
from protonrun.graphics.vulkan import PhysicalDevice

MODEL = "fsr4_model"
INDICATOR = "fsr4_indicator"
DXIL = "DXIL_SPIRV_CONFIG"
DISABLED_EXTENSIONS = "VKD3D_DISABLE_EXTENSIONS"
WORKAROUND = "wmma_rdna3_workaround"
INDICATOR_HANDLER = re.compile(
    rb"""^[ \t]*self\.check_environment\(\s*["']PROTON_FSR4_INDICATOR["']\s*,\s*["']fsr4hud["']\s*\)""",
    re.M,
)
WINE = "files/lib/wine"
VKD3D = "files/lib/wine/vkd3d-proton/x86_64-windows/d3d12core.dll"
NO_MODEL = Capability(State.UNKNOWN, "No explicit FSR 4 model requested")


def signatures(path: Path, magic: bytes, *markers: bytes) -> bool:
    try:
        with path.open("rb") as stream:
            data = stream.read(32 * 1024 * 1024)
    except OSError:
        return False
    return data.startswith(magic) and all(marker in data for marker in markers)


def model_interface(installation: Installation, model: str) -> Capability:
    wine = installation.root / WINE / "x86_64-unix/win32u.so"
    if signatures(
        wine, b"\x7fELF", b"FSR4_MODEL\0", b"PROTON_FSR4_MODEL\0", model.encode() + b"\0"
    ):
        return Capability(
            State.SUPPORTED, "Installed Wine exposes the requested AMD model override"
        )
    return Capability(
        State.UNKNOWN, "Installed Wine model override unverified; check the Proton build"
    )


def indicator_interface(installation: Installation) -> Capability:
    source = entry_point(installation.executable)
    if INDICATOR_HANDLER.search(source) and b'self.env["FSR_WATERMARK"] = "1"' in source:
        return Capability(State.SUPPORTED, "Proton exposes its FSR watermark switch")
    return Capability(State.UNKNOWN, "Proton FSR watermark switch unverified")


def emulation_interface(root: Path) -> bool:
    amdxc = root / WINE / "x86_64-windows/amdxc64.dll"
    markers = (b"DXIL_SPIRV_CONFIG\0", WORKAROUND.encode() + b"\0")
    return signatures(amdxc, b"MZ", *markers) and signatures(root / VKD3D, b"MZ", *markers)


def target(
    gpus: tuple[Gpu, ...], devices: tuple[PhysicalDevice, ...]
) -> tuple[PhysicalDevice | None, str | None]:
    physical = [device for device in devices if device.acceleration == "hardware"]
    if len(physical) != 1:
        return None, None
    device = physical[0]
    peers = [gpu for gpu in gpus if matches(gpu, device)]
    return device, peers[0].architecture if len(peers) == 1 else None


def lacks_emulation_features(device: PhysicalDevice) -> bool:
    return (
        device.cooperative_matrix is False
        or device.float16 is False
        or (device.extensions is not None and "VK_KHR_cooperative_matrix" not in device.extensions)
    )


def emulated(installation: Installation, device: PhysicalDevice) -> Capability:
    if lacks_emulation_features(device):
        return Capability(
            State.UNSUPPORTED, "Driver lacks the FP16 cooperative matrix path for emulation"
        )
    if not emulation_interface(installation.root):
        return Capability(
            State.UNKNOWN, "RDNA 3 FP8 emulation interface is unverified in Wine or VKD3D"
        )
    if device.driver_id != "DRIVER_ID_MESA_RADV" or not (
        device.cooperative_matrix and device.float16
    ):
        return Capability(
            State.UNKNOWN, "RDNA 3 FP8 emulation needs verified RADV FP16 cooperative matrices"
        )
    return Capability(State.SUPPORTED, "FP8 emulation via the reviewed RDNA 3 workaround")


def model_hardware(
    model: str, device: PhysicalDevice | None, architecture: str | None
) -> Capability:
    if device is None or device.vendor_id is None:
        return Capability(
            State.UNKNOWN,
            "Rendering GPU is unresolved; select a PCI rendering GPU to verify the model",
        )
    if device.vendor_id != "0x1002":
        return Capability(State.UNSUPPORTED, "Reviewed Wine model overrides only apply to AMD GPUs")
    if model == "fp8":
        return fp8_hardware(device, architecture)
    if native_fp8(device):
        return Capability(
            State.UNSUPPORTED, "The reviewed provider prefers native FP8 over an INT8 request"
        )
    return Capability(
        State.UNKNOWN,
        "Native integer model requested; DLL, driver and title compatibility unverified",
    )


def native_fp8(device: PhysicalDevice) -> bool:
    return device.float8_matrix is True and device.cooperative_matrix is True


def fp8_hardware(device: PhysicalDevice, architecture: str | None) -> Capability:
    if native_fp8(device):
        return Capability(State.SUPPORTED, "Host driver reports native FP8 cooperative matrices")
    missing_fp8 = device.float8_matrix is False or (
        device.extensions is not None and "VK_EXT_shader_float8" not in device.extensions
    )
    if architecture in {"RDNA 1", "RDNA 2"} and missing_fp8:
        return Capability(
            State.UNSUPPORTED, "This GPU lacks native FP8 and the RDNA 3 emulation path"
        )
    return Capability(State.UNKNOWN, "Native FP8 on this GPU and driver is unverified")


def emulation_status(
    installation: Installation, model: str, device: PhysicalDevice | None, architecture: str | None
) -> Capability:
    if model == "fp8" and device is not None and architecture in {"RDNA 3", "RDNA 3.5"}:
        if not native_fp8(device):
            return emulated(installation, device)
    return NO_MODEL


def effective_device(device: PhysicalDevice | None, disabled: str) -> PhysicalDevice | None:
    if device is None or not disabled:
        return device
    masked = re.split("[,;]", disabled)
    return replace(
        device,
        float8_matrix=False if "VK_EXT_shader_float8" in masked else device.float8_matrix,
        cooperative_matrix=False
        if "VK_KHR_cooperative_matrix" in masked
        else device.cooperative_matrix,
    )


def decisions(
    installation: Installation,
    gpus: tuple[Gpu, ...],
    devices: tuple[PhysicalDevice, ...],
    options: Mapping[str, str],
    upgrade: Capability,
    disabled_extensions: str,
) -> dict[str, Capability]:
    indicator = indicator_interface(installation) if INDICATOR in options else NO_MODEL
    model = options.get(MODEL)
    if model is None or upgrade.state != State.SUPPORTED:
        return {
            MODEL: upgrade if model else NO_MODEL,
            INDICATOR: indicator,
            "fsr4_model_hardware": NO_MODEL,
            "fsr4_model_emulation": NO_MODEL,
            "fsr4_model_dll": NO_MODEL,
        }
    interface = model_interface(installation, model)
    device, architecture = target(gpus, devices)
    device = effective_device(device, disabled_extensions)
    hardware = model_hardware(model, device, architecture)
    dll = (
        fsr4_manifest.lite_dll()
        if model == "int8_lite" and interface.state == State.SUPPORTED
        else NO_MODEL
    )
    return {
        MODEL: interface,
        INDICATOR: indicator,
        "fsr4_model_hardware": hardware,
        "fsr4_model_emulation": emulation_status(installation, model, device, architecture),
        "fsr4_model_dll": dll,
    }


def environment(
    status: dict[str, Capability], model: str | None, occupied: set[str], dxil: str | None
) -> tuple[dict[str, str], list[str]]:
    if model is None:
        return {}, []
    runtime = status[MODEL]
    if runtime.state != State.SUPPORTED:
        return {}, [f"FSR 4 model override skipped: {runtime.reason}"]
    hardware = status["fsr4_model_hardware"]
    emulation = status["fsr4_model_emulation"]
    dll = status["fsr4_model_dll"]
    for capability in (hardware, emulation, dll):
        if capability.state in {State.UNSUPPORTED, State.UNAVAILABLE}:
            raise ValueError(f"{MODEL}={model}: {capability.reason}")
    if emulation is not NO_MODEL and emulation.state == State.UNKNOWN:
        return {}, [f"FSR 4 model override skipped: {emulation.reason}"]
    variables = {"FSR4_MODEL": model}
    if emulation.state == State.SUPPORTED:
        variables.update(emulation_environment(occupied, dxil))
    warnings = []
    if model == "int8_lite" and dll.state == State.UNKNOWN:
        warnings.append(dll.reason)
    return variables, warnings


def emulation_environment(occupied: set[str], dxil: str | None) -> dict[str, str]:
    if DXIL not in occupied:
        return {DXIL: WORKAROUND}
    if dxil == WORKAROUND:
        return {}
    raise ValueError(
        "FSR 4 FP8 emulation conflicts with DXIL_SPIRV_CONFIG; the runtime requires the exact "
        "wmma_rdna3_workaround value. Remove the external setting or choose another model."
    )
