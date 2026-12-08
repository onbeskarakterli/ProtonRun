from dataclasses import replace

import pytest

from protonrun.graphics import gpu_choices, mango
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.hud import mango_config
from protonrun.graphics.vulkan import parse_summary


def test_ambiguous_model_uses_unambiguous_pci_label(monkeypatch: pytest.MonkeyPatch) -> None:
    gpu = Gpu("0000:18:00.0", "0x1002", "0x164e", "AMD", "amdgpu", (), None)
    peers = (gpu, replace(gpu, pci="0000:03:00.0"))
    vulkan = parse_summary(
        "Vulkan Instance Version: 1.4.363\nGPU0:\n"
        "  vendorID = 0x1002\n  deviceID = 0x164e\n  deviceName = AMD Graphics\n"
        "  deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n  driverID = DRIVER_ID_MESA_RADV\n"
    )
    monkeypatch.setattr(gpu_choices, "installed_pci_models", lambda _: {})
    assert gpu_choices.monitoring_label(gpu.pci, peers, vulkan) == "PCI 0000-18-00.0"
    assert gpu_choices.monitoring_label(gpu.pci, (), vulkan) == "PCI 0000-18-00.0"


@pytest.mark.parametrize(
    ("vendor", "name", "kind", "pci_name", "expected"),
    [
        (
            "AMD",
            "AMD Ryzen 7 7800X3D 8-Core Processor (RADV RAPHAEL)",
            "INTEGRATED_GPU",
            "Raphael [Radeon Graphics]",
            "AMD iGPU",
        ),
        (
            "AMD",
            "AMD Ryzen 7 with Radeon Graphics",
            "INTEGRATED_GPU",
            "Rembrandt [Radeon 680M]",
            "Radeon 680M",
        ),
        ("AMD", "AMD Radeon RX 7900 XT (RADV NAVI31)", "DISCRETE_GPU", "", "Radeon RX 7900 XT"),
        ("Intel", "Intel(R) UHD Graphics 770", "INTEGRATED_GPU", "", "UHD Graphics 770"),
        ("Intel", "Intel Core Ultra 7", "INTEGRATED_GPU", "", "Intel iGPU"),
        ("NVIDIA", "NVIDIA GeForce RTX 4070", "DISCRETE_GPU", "", "GeForce RTX 4070"),
        ("NVIDIA", "Unknown device", "DISCRETE_GPU", "", "NVIDIA dGPU"),
    ],
)
def test_monitoring_model_prefers_graphics_identification(
    monkeypatch: pytest.MonkeyPatch, vendor: str, name: str, kind: str, pci_name: str, expected: str
) -> None:
    vendor_id = {"AMD": "0x1002", "Intel": "0x8086", "NVIDIA": "0x10de"}[vendor]
    gpu = Gpu("0000:18:00.0", vendor_id, "0x164e", vendor, None, (), None)
    vulkan = parse_summary(
        "Vulkan Instance Version: 1.4.363\nGPU0:\n"
        f"  vendorID = {vendor_id}\n  deviceID = 0x164e\n  deviceName = {name}\n"
        f"  deviceType = PHYSICAL_DEVICE_TYPE_{kind}\n"
    )
    monkeypatch.setattr(
        gpu_choices, "installed_pci_models", lambda _: {(vendor_id, "0x164e"): pci_name}
    )
    assert gpu_choices.monitoring_label(gpu.pci, (gpu,), vulkan) == expected


def test_gpu_label_serialization_escapes_environment_delimiters() -> None:
    assert (
        mango.label_field("AMD: Model,+;fps=999\\\n\0Tail", "0000:18:00.0")
        == r"custom_text=AMD\: Model\,+\;fps\=999/ Tail"
    )
    assert mango.label_field(" \n", "0000:18:00.0") == "custom_text=PCI 0000-18-00.0"


def test_long_label_has_a_separate_row_without_reordering_metrics() -> None:
    options = {
        "mangohud_preset": "basic",
        "mangohud_gpu_name": "on",
        "mangohud_order": "cpu_stats,gpu_stats,fps",
    }
    config = mango_config(options, "0000:18:00.0", "GeForce RTX " + "W" * 70)["MANGOHUD_CONFIG"]
    rows = [field for field in config.split(",") if field.startswith("custom_text=")]
    assert rows == ["custom_text=GeForce RTX " + "W" * 15 + "…"]
    assert (
        config.index("cpu_stats=1")
        < config.index(rows[0])
        < config.index("gpu_stats=1")
        < config.index("fps=1")
    )
    assert "gpu_text=" not in config and "gpu_name=0" in config
