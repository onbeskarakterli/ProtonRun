"""MangoHud keyboard and PCI telemetry settings verified against its Linux source."""

from dataclasses import dataclass

from protonrun.core.graphics import Capability, State
from protonrun.core.settings import Backend
from protonrun.graphics.mango_inventory import RenderInventory

SHORTCUT_FIELDS = {
    "mangohud_toggle": ("toggle_hud", "Shift_R+F12"),
    "mangohud_toggle_preset": ("toggle_preset", "Shift_R+F10"),
    "mangohud_toggle_position": ("toggle_hud_position", "Shift_R+F11"),
}
# Other upstream defaults outside the allowed key choices cannot collide.
RESERVED_SHORTCUTS = {"Shift_R+F9": "reset_fps_metrics"}
MONITORING_KEYS = {"mangohud_gpu_mode", "mangohud_gpu", "mangohud_gpu_name"}
INDEXED_MODES = {"follow", "specific"}


def shortcuts(options: dict[str, str]) -> tuple[str, ...]:
    assigned = dict(RESERVED_SHORTCUTS)
    overrides = []
    for key, (action, default) in SHORTCUT_FIELDS.items():
        value = options.get(key, default)
        if value in assigned:
            raise ValueError(
                f"MangoHud shortcut {value} conflicts between {assigned[value]} and {action}"
            )
        assigned[value] = action
        if key in options:
            overrides.append(f"{action}={value}")
    return tuple(overrides)


@dataclass(frozen=True)
class MonitoringSelection:
    pci: str
    index: int
    slots: tuple[str | None, ...]
    umu_inventory: RenderInventory | None = None


def monitoring_status(
    pci: str,
    backend: Backend,
    version: str | None,
    slots: tuple[str | None, ...] | None,
    umu_inventory: RenderInventory | None = None,
) -> tuple[Capability, int | None]:
    if backend == Backend.UMU:
        if umu_inventory is None:
            return Capability(
                State.UNKNOWN, "UMU container DRM order has not been verified; supply --umu-drm-log"
            ), None
        slots = tuple(identity for _, identity in umu_inventory)
    if version != "0.8.4":
        return Capability(
            State.UNKNOWN, "MangoHud index mapping requires verified version 0.8.4"
        ), None
    if slots is None:
        return Capability(
            State.UNKNOWN, "MangoHud DRM inventory could not be read completely"
        ), None
    source = {
        Backend.DIRECT: "Direct Proton's host DRM inventory",
        Backend.UMU: "the recorded UMU DRM inventory, matching the current host",
    }[backend]
    return pci_match(pci, slots, source)


def pci_match(
    pci: str, slots: tuple[str | None, ...], source: str
) -> tuple[Capability, int | None]:
    indices = [index for index, identity in enumerate(slots) if identity == pci]
    if not indices:
        return Capability(
            State.UNAVAILABLE, f"PCI GPU {pci} is absent from the MangoHud DRM inventory"
        ), None
    if len(indices) != 1:
        return Capability(State.UNKNOWN, f"PCI GPU {pci} has ambiguous MangoHud render slots"), None
    return Capability(State.SUPPORTED, f"Unique PCI match in {source}"), indices[0]


def monitoring_selection(
    options: dict[str, str],
    backend: Backend,
    version: str | None,
    slots: tuple[str | None, ...] | None,
    umu_inventory: RenderInventory | None = None,
) -> MonitoringSelection | None:
    mode = options.get("mangohud_gpu_mode")
    if mode not in INDEXED_MODES:
        return None
    key = "gpu" if mode == "follow" else "mangohud_gpu"
    pci = options.get(key)
    if pci is None:
        raise ValueError(f"MangoHud {mode} monitoring requires an explicit {key} PCI address")
    status, index = monitoring_status(pci, backend, version, slots, umu_inventory)
    if index is None:
        raise ValueError(f"MangoHud monitoring: {status.reason} ({status.state.value})")
    if umu_inventory is not None:
        slots = tuple(identity for _, identity in umu_inventory)
    assert slots is not None
    return MonitoringSelection(pci, index, slots, umu_inventory)


def refresh_config(
    config: str, selected: MonitoringSelection, slots: tuple[str | None, ...] | None
) -> str:
    if slots == selected.slots:
        return config
    status, index = monitoring_status(selected.pci, Backend.DIRECT, "0.8.4", slots)
    if index is None:
        raise ValueError(f"MangoHud monitoring changed during launch preparation: {status.reason}")
    previous = f"gpu_list={selected.index}"
    fields = config.split(",")
    if fields.count(previous) != 1:
        raise ValueError("MangoHud configuration lost its reviewed GPU selector")
    return ",".join(f"gpu_list={index}" if field == previous else field for field in fields)
