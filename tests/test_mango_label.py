from dataclasses import replace

import pytest

from protonrun.graphics import gpu_choices, mango
from protonrun.graphics.hardware import Gpu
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


def test_gpu_label_serialization_handles_both_parser_layers() -> None:
    assert (
        mango.label_field("AMD: Model,+;fps_limit=999\\\n\0Tail", "0000:18:00.0")
        == r"gpu_text=AMD Model plus \;fps_limit\=999/ Tail"
    )
    assert mango.label_field(" ,:\n", "0000:18:00.0") == "gpu_text=PCI 0000-18-00.0"
    field = mango.label_field("é" * 300, "0000:18:00.0")
    assert field == "gpu_text=" + "é" * 127
