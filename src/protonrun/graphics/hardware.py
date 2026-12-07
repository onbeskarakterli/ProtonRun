"""Read GPU facts from the Linux PCI and DRM sysfs interfaces."""

from dataclasses import dataclass
from pathlib import Path

from protonrun.core.graphics_options import PCI_ADDRESS

VENDORS = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
AMD_GC = {
    (10, 1): "RDNA 1",
    (10, 3): "RDNA 2",
    (11, 0): "RDNA 3",
    (11, 5): "RDNA 3.5",
    (12, 0): "RDNA 4",
}


@dataclass(frozen=True)
class Gpu:
    pci: str
    vendor_id: str | None
    device_id: str | None
    vendor: str | None
    kernel_driver: str | None
    nodes: tuple[str, ...]
    architecture: str | None


def read_value(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None


def children(path: Path) -> tuple[Path, ...]:
    try:
        return tuple(sorted(path.iterdir()))
    except OSError:
        return ()


def driver(path: Path) -> str | None:
    try:
        return path.joinpath("driver").resolve(strict=True).name
    except (OSError, RuntimeError):
        return None


def architecture(path: Path, kernel: str | None) -> str | None:
    if kernel != "amdgpu":
        return None
    gc = path / "ip_discovery/die/0/GC/0"
    major, minor = read_value(gc / "major"), read_value(gc / "minor")
    if major is None or minor is None or not (major.isdecimal() and minor.isdecimal()):
        return None
    return AMD_GC.get((int(major), int(minor)))


def inventory(sysfs: Path = Path("/sys"), dev: Path = Path("/dev")) -> tuple[Gpu, ...]:
    result = []
    for path in children(sysfs / "bus/pci/devices"):
        kind = read_value(path / "class")
        if PCI_ADDRESS.fullmatch(path.name) and kind is not None and kind.startswith("0x03"):
            result.append(read_gpu(path, dev))
    return tuple(result)


def read_gpu(path: Path, dev: Path) -> Gpu:
    vendor = read_value(path / "vendor")
    kernel = driver(path)
    nodes = tuple(
        str(dev / "dri" / node.name)
        for node in children(path / "drm")
        if node.name.startswith(("card", "renderD")) and (dev / "dri" / node.name).is_char_device()
    )
    return Gpu(
        path.name,
        vendor,
        read_value(path / "device"),
        VENDORS.get(vendor or ""),
        kernel,
        nodes,
        architecture(path, kernel),
    )
