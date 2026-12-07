"""Optional Vulkan observations from the upstream vulkaninfo utility."""

import re
import subprocess
from dataclasses import dataclass, replace
from shutil import which

from protonrun.core.graphics import Capability, State

DEVICE = re.compile(r"^[ \t]*GPU\d+:[ \t]*$", re.M)
FIELDS = (
    "vendorID",
    "deviceID",
    "deviceType",
    "deviceName",
    "driverID",
    "driverName",
    "apiVersion",
)


@dataclass(frozen=True)
class PhysicalDevice:
    vendor_id: str | None
    device_id: str | None
    kind: str | None
    name: str | None
    driver_id: str | None
    driver_name: str | None
    api_version: str | None
    driver_version: str | None
    extensions: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Vulkan:
    status: Capability
    loader_version: str | None = None
    instance_extensions: tuple[str, ...] = ()
    devices: tuple[PhysicalDevice, ...] = ()
    layers: tuple[str, ...] = ()


def fields(text: str) -> PhysicalDevice:
    values: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() in FIELDS:
            values.setdefault(key.strip(), value.strip())
    return PhysicalDevice(
        vendor_id=values.get("vendorID"),
        device_id=values.get("deviceID"),
        kind=values.get("deviceType"),
        name=values.get("deviceName"),
        driver_id=values.get("driverID"),
        driver_name=values.get("driverName"),
        api_version=values.get("apiVersion"),
        driver_version=values.get("driverVersion"),
    )


def parse_summary(output: str) -> Vulkan:
    header, *blocks = DEVICE.split(output)
    loader = re.search(r"^Vulkan Instance Version:\s*(\d+\.\d+\.\d+)", header, re.M)
    if loader is None:
        return Vulkan(Capability(State.UNKNOWN, "Unrecognized vulkaninfo output"))
    devices = tuple(device for block in blocks if (device := fields(block)).vendor_id)
    status = (
        Capability(State.SUPPORTED, "Vulkan loader and physical devices enumerated")
        if devices
        else Capability(State.UNAVAILABLE, "Loader responded but no physical devices were reported")
    )
    extensions = tuple(sorted(set(re.findall(r"^\s*(VK_(?!LAYER_)\w+)\s+:", header, re.M))))
    layers = tuple(sorted(set(re.findall(r"^\s*(VK_LAYER_\w+)\s+", header, re.M))))
    return Vulkan(status, loader[1], extensions, devices, layers)


def probe(path: str, *, detailed: bool = False) -> Vulkan:
    executable = which("vulkaninfo", path=path)
    if executable is None:
        return Vulkan(Capability(State.UNKNOWN, "vulkaninfo is absent; Vulkan was not probed"))
    try:
        summary = parse_summary(vulkaninfo(executable, "--summary"))
    except (OSError, subprocess.SubprocessError):
        return Vulkan(Capability(State.UNKNOWN, "vulkaninfo could not enumerate host Vulkan"))
    if detailed and summary.devices:
        return add_extensions(summary, executable)
    return summary


def vulkaninfo(executable: str, *arguments: str) -> str:
    return subprocess.run(
        [executable, *arguments],
        capture_output=True,
        timeout=5,
        check=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def add_extensions(summary: Vulkan, executable: str) -> Vulkan:
    try:
        output = vulkaninfo(executable)
    except (OSError, subprocess.SubprocessError):
        return summary
    _, separator, details = output.partition("Device Properties and Extensions")
    if not separator:
        return summary
    blocks = DEVICE.split(details)[1:]
    if len(blocks) != len(summary.devices):
        return summary
    return replace(
        summary,
        devices=tuple(
            device_extensions(device, block)
            for device, block in zip(summary.devices, blocks, strict=True)
        ),
    )


def device_extensions(device: PhysicalDevice, block: str) -> PhysicalDevice:
    observed = fields(block)
    if (device.vendor_id, device.device_id, device.name) != (
        observed.vendor_id,
        observed.device_id,
        observed.name,
    ):
        return device
    _, separator, extensions = block.partition("Device Extensions")
    if not separator:
        return device
    section = extensions.partition("VkQueueFamilyProperties")[0]
    values = tuple(sorted(set(re.findall(r"^\s*(VK_\w+)\s+:", section, re.M))))
    return replace(device, extensions=values or None)
