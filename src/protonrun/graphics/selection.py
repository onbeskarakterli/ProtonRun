"""Resolve a PCI selection against the observed host Vulkan driver."""

from protonrun.core.graphics import Capability, State
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.vulkan import PhysicalDevice, Vulkan

MESA_DRIVERS = {"DRIVER_ID_MESA_RADV", "DRIVER_ID_INTEL_OPEN_SOURCE_MESA"}
MESA_KERNELS = {"amdgpu", "i915", "xe"}


def matches(gpu: Gpu, device: PhysicalDevice) -> bool:
    return (
        gpu.vendor_id is not None
        and gpu.device_id is not None
        and (gpu.vendor_id, gpu.device_id) == (device.vendor_id, device.device_id)
    )


def physical_device(gpu: Gpu, inventory: tuple[Gpu, ...], vulkan: Vulkan) -> PhysicalDevice | None:
    devices = tuple(
        device
        for device in vulkan.devices
        if device.acceleration == "hardware" and matches(gpu, device)
    )
    peers = tuple(
        item
        for item in inventory
        if (item.vendor_id, item.device_id) == (gpu.vendor_id, gpu.device_id)
    )
    return devices[0] if len(devices) == len(peers) == 1 else None


def selection(
    pci: str, inventory: tuple[Gpu, ...], vulkan: Vulkan
) -> tuple[Capability, dict[str, str]]:
    gpu = next((item for item in inventory if item.pci == pci), None)
    if gpu is None:
        return Capability(State.UNAVAILABLE, "PCI GPU is absent from sysfs"), {}
    device = physical_device(gpu, inventory, vulkan)
    if device is None:
        return Capability(State.UNKNOWN, "Vulkan GPU identity is unavailable or ambiguous"), {}
    if device.driver_id in MESA_DRIVERS and gpu.kernel_driver in MESA_KERNELS:
        address = pci.replace(":", "_").replace(".", "_")
        return Capability(State.SUPPORTED, "Mesa Vulkan PCI device selection"), {
            "DRI_PRIME": f"pci-{address}!"
        }
    if device.driver_id == "DRIVER_ID_NVIDIA_PROPRIETARY" and gpu.kernel_driver == "nvidia":
        return nvidia_selection(inventory, vulkan)
    return Capability(State.UNSUPPORTED, "No verified GPU selector for this driver"), {}


def nvidia_selection(
    inventory: tuple[Gpu, ...], vulkan: Vulkan
) -> tuple[Capability, dict[str, str]]:
    if "VK_LAYER_NV_optimus" not in vulkan.layers:
        return Capability(State.UNKNOWN, "NVIDIA Optimus Vulkan layer is unverified"), {}
    if sum(item.vendor == "NVIDIA" for item in inventory) != 1:
        return Capability(State.UNSUPPORTED, "NVIDIA offload cannot identify this GPU uniquely"), {}
    return Capability(State.SUPPORTED, "Single NVIDIA proprietary PRIME offload target"), {
        "__NV_PRIME_RENDER_OFFLOAD": "1",
        "__GLX_VENDOR_LIBRARY_NAME": "nvidia",
        "__VK_LAYER_NV_optimus": "NVIDIA_only",
    }
