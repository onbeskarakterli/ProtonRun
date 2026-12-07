"""Read the DRM sequence used by MangoHud 0.8.4 without sampling telemetry."""

import re
from pathlib import Path
from stat import S_ISDIR, S_ISLNK

from protonrun.core.graphics_options import PCI_ADDRESS

MONITORING_DRIVERS = {"amdgpu", "nvidia", "i915", "xe", "panfrost", "panthor", "msm_dpu", "msm_drm"}
RENDER_NODE = re.compile(r"renderD[0-9]+")


def driver_name(path: Path) -> str | None:
    try:
        # MangoHud skips render nodes with no bound driver or no driver symlink.
        path.stat()
        if S_ISLNK(path.lstat().st_mode):
            return path.readlink().name
    except FileNotFoundError:
        return None
    return None


def drm_slot(entry: Path) -> tuple[bool, str | None]:
    """Return whether the entry takes a slot and its PCI identity, if any."""
    device = entry / "device"
    driver = driver_name(device / "driver")
    if driver not in MONITORING_DRIVERS:
        return False, None
    if (device / "subsystem").resolve(strict=True).name != "pci":
        return True, None
    pci = device.readlink().name
    if PCI_ADDRESS.fullmatch(pci) is None:
        raise ValueError("Malformed DRM PCI link")
    return True, pci


def slots_in(drm: Path) -> tuple[str | None, ...]:
    slots = []
    # Upstream collects the render-node names into a std::set<std::string>.
    for entry in sorted(drm.iterdir()):
        if RENDER_NODE.fullmatch(entry.name) and S_ISDIR(entry.stat().st_mode):
            included, pci = drm_slot(entry)
            if included:
                slots.append(pci)
    return tuple(slots)


def inventory(drm: Path = Path("/sys/class/drm")) -> tuple[str | None, ...] | None:
    try:
        return slots_in(drm)
    except (OSError, RuntimeError, ValueError):
        # An unreadable slot can shift every subsequent index.
        return None
