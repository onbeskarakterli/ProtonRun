"""Read the DRM sequence used by MangoHud 0.8.4 without sampling telemetry."""

import re
from pathlib import Path
from stat import S_ISDIR, S_ISLNK

from protonrun.core.graphics_options import PCI_ADDRESS

MONITORING_DRIVERS = {"amdgpu", "nvidia", "i915", "xe", "panfrost", "panthor", "msm_dpu", "msm_drm"}
RENDER_NODE = re.compile(r"renderD[0-9]+")
LOG_ROW = re.compile(
    r" (renderD[0-9]+), driver: ([a-z0-9_]+), "
    r"vendor_id: [0-9a-f]+ device_id: [0-9a-f]+ pci_dev: *(\S*)"
)
LOG_MARKER = "GPU Found: node_name:"
MAX_LOG_BYTES = 1 << 20
RenderInventory = tuple[tuple[str, str | None], ...]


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


def entries_in(drm: Path) -> RenderInventory:
    entries = []
    # Upstream collects the render-node names into a std::set<std::string>.
    for entry in sorted(drm.iterdir()):
        if RENDER_NODE.fullmatch(entry.name) and S_ISDIR(entry.stat().st_mode):
            included, pci = drm_slot(entry)
            if included:
                entries.append((entry.name, pci))
    return tuple(entries)


def render_inventory(drm: Path = Path("/sys/class/drm")) -> RenderInventory | None:
    try:
        return entries_in(drm)
    except (OSError, RuntimeError, ValueError):
        # An unreadable slot can shift every subsequent index.
        return None


def inventory(drm: Path = Path("/sys/class/drm")) -> tuple[str | None, ...] | None:
    entries = render_inventory(drm)
    return tuple(pci for _, pci in entries) if entries is not None else None


def parse_log(output: str) -> RenderInventory:
    rows: list[tuple[str, str, str | None]] = []
    for line in output.splitlines():
        _, marker, row = line.partition(LOG_MARKER)
        if not marker:
            continue
        match = LOG_ROW.fullmatch(row)
        if match is None:
            raise ValueError("Malformed MangoHud GPU row in UMU DRM log")
        node, driver, pci = match.groups()
        if driver not in MONITORING_DRIVERS:
            raise ValueError("Unsupported MangoHud driver in UMU DRM log")
        if pci and PCI_ADDRESS.fullmatch(pci) is None:
            raise ValueError("Malformed PCI identity in UMU DRM log")
        rows.append((node, driver, pci or None))
    if not rows:
        raise ValueError("No MangoHud GPU rows found in UMU DRM log")
    return normalize_passes(rows)


def normalize_passes(rows: list[tuple[str, str, str | None]]) -> RenderInventory:
    # Every pass must contain all distinct render nodes in the same order.
    size = len({node for node, _, _ in rows})
    first = rows[:size]
    if any(rows[start : start + size] != first for start in range(size, len(rows), size)):
        raise ValueError("UMU DRM log contains conflicting or incomplete MangoHud inventories")
    return tuple((node, pci) for node, _, pci in first)


def verify_umu_log(path: Path) -> RenderInventory:
    if not path.is_file():
        raise ValueError("UMU DRM log must be a readable regular file")
    with path.open("rb") as stream:
        output = stream.read(MAX_LOG_BYTES)
    if len(output) == MAX_LOG_BYTES:
        raise ValueError("UMU DRM log may be truncated; capture a shorter session")
    entries = parse_log(output.decode(errors="replace"))
    if entries != render_inventory():
        raise ValueError("UMU DRM log differs from the current host render-node inventory")
    return entries
