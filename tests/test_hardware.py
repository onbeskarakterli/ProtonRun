import socket
from pathlib import Path

import pytest

from protonrun.core.graphics import State
from protonrun.graphics.components import components
from protonrun.graphics.display import display
from protonrun.graphics.hardware import inventory
from protonrun.graphics.selection import selection
from protonrun.graphics.vulkan import probe

AMD = "0000:03:00.0"
INTEL = "0000:00:02.0"
NVIDIA = "0000:05:00.0"
DEVICES = (
    (AMD, "0x1002", "0x744c", "amdgpu", "MESA_RADV", "DISCRETE_GPU"),
    (INTEL, "0x8086", "0x46a6", "i915", "INTEL_OPEN_SOURCE_MESA", "INTEGRATED_GPU"),
    (NVIDIA, "0x10de", "0x9999", "nvidia", "NVIDIA_PROPRIETARY", "DISCRETE_GPU"),
)
SUMMARY = """Vulkan Instance Version: 1.4.328
Instance Extensions:
  VK_KHR_surface : extension revision 25
Instance Layers:
  VK_LAYER_MANGOHUD_overlay (MangoHud) Vulkan version 1.3.0
  VK_LAYER_NV_optimus (NVIDIA Optimus layer) Vulkan version 1.3.0
Devices:
"""


def tool(directory: Path, name: str, script: str) -> Path:
    executable = directory / name
    executable.write_text("#!/bin/sh\n" + script)
    executable.chmod(0o700)
    return executable


def pci_device(root: Path, pci: str, vendor: str, device: str, driver: str) -> Path:
    path = root / "bus/pci/devices" / pci
    path.mkdir(parents=True)
    (path / "class").write_text("0x030000\n")
    (path / "vendor").write_text(vendor)
    (path / "device").write_text(device)
    kernel = root / "bus/pci/drivers" / driver
    kernel.mkdir(parents=True, exist_ok=True)
    (path / "driver").symlink_to(kernel)
    return path


def vulkan_devices() -> str:
    return "".join(
        f"\tGPU{index}:\n\t\tvendorID = {vendor}\n\t\tdeviceID = {device}\n"
        f"\t\tdeviceName = Fixture {index}\n\t\tdeviceType = PHYSICAL_DEVICE_TYPE_{kind}\n"
        f"\t\tdriverID = DRIVER_ID_{driver}\n\t\tapiVersion = 1.4.328\n"
        for index, (_, vendor, device, _, driver, kind) in enumerate(DEVICES)
    )


def test_inventory_uses_kernel_and_vulkan_evidence_without_default_gpu(tmp_path: Path) -> None:
    for pci, vendor, device, kernel, _, _ in DEVICES:
        path = pci_device(tmp_path, pci, vendor, device, kernel)
        if pci == AMD:
            gc = path / "ip_discovery/die/0/GC/0"
            gc.mkdir(parents=True)
            (gc / "major").write_text("11\n")
            (gc / "minor").write_text("0\n")
            (path / "drm/renderD128").mkdir(parents=True)
    tool(tmp_path, "vulkaninfo", "cat <<'EOF_VK'\n" + SUMMARY + vulkan_devices() + "EOF_VK\n")
    gpus = inventory(tmp_path, Path("/dev"))
    vulkan = probe(str(tmp_path))
    assert {gpu.vendor for gpu in gpus} == {"AMD", "Intel", "NVIDIA"}
    assert next(gpu for gpu in gpus if gpu.pci == AMD).architecture == "RDNA 3"
    assert next(gpu for gpu in gpus if gpu.pci == NVIDIA).architecture is None
    assert {item.kind for item in vulkan.devices} == {
        "PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU",
        "PHYSICAL_DEVICE_TYPE_DISCRETE_GPU",
    }
    assert vulkan.loader_version == "1.4.328"
    assert vulkan.instance_extensions == ("VK_KHR_surface",)


def test_selects_unique_mesa_and_nvidia_devices(tmp_path: Path) -> None:
    for pci, vendor, device, kernel, _, _ in DEVICES:
        pci_device(tmp_path, pci, vendor, device, kernel)
    tool(tmp_path, "vulkaninfo", "cat <<'EOF_VK'\n" + SUMMARY + vulkan_devices() + "EOF_VK\n")
    gpus = inventory(tmp_path)
    vulkan = probe(str(tmp_path))
    assert selection(AMD, gpus, vulkan)[1] == {"DRI_PRIME": "pci-0000_03_00_0!"}
    assert selection(INTEL, gpus, vulkan)[1] == {"DRI_PRIME": "pci-0000_00_02_0!"}
    assert selection(NVIDIA, gpus, vulkan)[1]["__VK_LAYER_NV_optimus"] == "NVIDIA_only"
    pci_device(tmp_path, "0000:06:00.0", "0x10de", "0x9999", "nvidia")
    assert selection(NVIDIA, inventory(tmp_path), vulkan)[0].state == State.UNKNOWN


def test_absent_and_unreadable_sysfs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert inventory(tmp_path) == ()
    pci_device(tmp_path, AMD, "0xffff", "0x0000", "amdgpu")
    (gpu,) = inventory(tmp_path)
    assert gpu.vendor is None and gpu.architecture is None

    def inaccessible(_path: Path) -> list[Path]:
        raise PermissionError

    monkeypatch.setattr(Path, "iterdir", inaccessible)
    assert inventory(tmp_path) == ()


def test_failed_optional_tools_leave_compatibility_unknown(tmp_path: Path) -> None:
    assert probe(str(tmp_path)).status.state == State.UNKNOWN
    assert components(str(tmp_path), versions=True).gamescope_version is None
    tool(tmp_path, "vulkaninfo", "exit 4\n")
    assert probe(str(tmp_path)).status.state == State.UNKNOWN


def test_detailed_vulkan_extensions_and_optional_versions(tmp_path: Path) -> None:
    table = vulkan_devices()
    detailed = table.replace(
        "apiVersion = 1.4.328\n",
        """apiVersion = 1.4.328
    Device Extensions: count = 1
        VK_EXT_graphics_pipeline_library : extension revision 1
    VkQueueFamilyProperties:
""",
    )
    tool(
        tmp_path,
        "vulkaninfo",
        "if [ \"$1\" = --summary ]; then\ncat <<'EOF_VK'\n"
        + SUMMARY
        + table
        + "EOF_VK\nelse\ncat <<'EOF_VK'\nDevice Properties and Extensions:\n"
        + detailed
        + "EOF_VK\nfi\n",
    )
    for name in ("mangohud", "gamemoderun", "gamemoded", "gamescope"):
        tool(tmp_path, name, "echo 'version 1.2.3' >&2\n")
    observed = probe(str(tmp_path), detailed=True)
    assert observed.devices[0].extensions == ("VK_EXT_graphics_pipeline_library",)
    result = components(str(tmp_path), versions=True)
    assert result.mangohud_version == result.gamemode_version == result.gamescope_version == "1.2.3"


@pytest.mark.parametrize(
    ("environment", "expected"),
    [
        ({}, "unknown"),
        ({"XDG_SESSION_TYPE": "tty"}, "headless"),
        ({"DISPLAY": ":1"}, "x11"),
        ({"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":1"}, "wayland"),
    ],
)
def test_session_and_hdr_certainty(environment: dict[str, str], expected: str) -> None:
    result = display(environment)
    assert result.session == expected
    assert result.wayland.state == State.UNAVAILABLE
    assert result.hdr.state == State.UNKNOWN


def test_wayland_socket_does_not_confirm_xwayland_or_hdr(tmp_path: Path) -> None:
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(tmp_path / "wayland-0"))
        result = display(
            {"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": str(tmp_path), "DISPLAY": ":0"}
        )
    assert result.wayland.state == State.SUPPORTED
    assert result.xwayland.state == result.hdr.state == State.UNKNOWN


@pytest.mark.parametrize(
    ("kinds", "hardware"),
    [
        (("DISCRETE_GPU",), State.SUPPORTED),
        (("CPU",), State.UNAVAILABLE),
        (("CPU", "DISCRETE_GPU"), State.SUPPORTED),
        (("VIRTUAL_GPU",), State.UNKNOWN),
    ],
)
def test_vulkan_preserves_driver_version_and_distinguishes_software(
    tmp_path: Path, kinds: tuple[str, ...], hardware: State
) -> None:
    blocks = []
    for index, kind in enumerate(kinds):
        driver = "MESA_LLVMPIPE" if kind == "CPU" else "MESA_RADV"
        vendor, device = ("0x10005", "0x0000") if kind == "CPU" else ("0x1002", "0x744c")
        blocks.append(
            f"\tGPU{index}:\n\t\tapiVersion = 1.4.363\n"
            "\t\tdriverVersion = 25.3.3 (104984579)\n"
            f"\t\tvendorID = {vendor}\n\t\tdeviceID = {device}\n"
            f"\t\tdeviceType = PHYSICAL_DEVICE_TYPE_{kind}\n\t\tdriverID = DRIVER_ID_{driver}\n"
        )
    output = "Vulkan Instance Version: 1.4.363\nDevices:\n" + "".join(blocks)
    tool(tmp_path, "vulkaninfo", "cat <<'EOF_VK'\n" + output + "EOF_VK\n")
    pci_device(tmp_path, AMD, "0x1002", "0x744c", "amdgpu")
    observed = probe(str(tmp_path))
    assert observed.status.state == State.SUPPORTED
    assert observed.hardware.state == hardware
    assert len(observed.devices) == len(kinds)
    assert all(device.driver_version == "25.3.3 (104984579)" for device in observed.devices)
    expected = {"DRI_PRIME": "pci-0000_03_00_0!"} if hardware == State.SUPPORTED else {}
    assert selection(AMD, inventory(tmp_path), observed)[1] == expected


def test_component_versions_preserve_prefixed_and_plain_numbers(tmp_path: Path) -> None:
    tool(tmp_path, "mangohud", "echo v0.8.4\n")
    tool(tmp_path, "gamescope", "echo 'gamescope version 3.16.15' >&2\n")
    tool(tmp_path, "gamemoded", "echo 'gamemode version 1.8.2'\n")
    installed = components(str(tmp_path), versions=True)
    assert installed.mangohud_version == "0.8.4"
    assert installed.gamescope_version == "3.16.15"
    assert installed.gamemode_version == "1.8.2"
