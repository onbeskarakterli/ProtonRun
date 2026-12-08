"""MangoHud keyboard and PCI telemetry settings verified against its Linux source."""

from protonrun.core.graphics import Capability, State
from protonrun.core.graphics_options import PCI_ADDRESS
from protonrun.graphics.mango_inventory import RenderInventory

SHORTCUT_FIELDS = {
    "mangohud_toggle": ("toggle_hud", "Shift_R+F12"),
    "mangohud_toggle_preset": ("toggle_preset", "Shift_R+F10"),
    "mangohud_toggle_position": ("toggle_hud_position", "Shift_R+F11"),
}
# Other upstream defaults outside the allowed key choices cannot collide.
RESERVED_SHORTCUTS = {"Shift_R+F9": "reset_fps_metrics"}
MONITORING_KEYS = {"mangohud_gpu_mode", "mangohud_gpu", "mangohud_gpu_name"}
PCI_MODES = {"follow", "specific"}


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


def pci_status(pci: str, slots: tuple[str | None, ...] | None, source: str) -> Capability:
    if slots is None:
        return Capability(State.UNKNOWN, f"{source} could not be read completely")
    count = slots.count(pci)
    if not count:
        return Capability(State.UNAVAILABLE, f"PCI GPU {pci} is absent from {source}")
    if count != 1:
        return Capability(State.UNKNOWN, f"PCI GPU {pci} is ambiguous in {source}")
    return Capability(State.SUPPORTED, f"Unique PCI match in {source}")


def monitoring_status(
    pci: str,
    version: str | None,
    slots: tuple[str | None, ...] | None,
    umu_inventory: RenderInventory | None = None,
) -> Capability:
    if version != "0.8.4":
        return Capability(State.UNKNOWN, "MangoHud PCI selection requires verified version 0.8.4")
    host = pci_status(pci, slots, "the host MangoHud DRM inventory")
    if host.state != State.SUPPORTED or umu_inventory is None:
        return host
    return pci_status(
        pci, tuple(identity for _, identity in umu_inventory), "the recorded UMU DRM inventory"
    )


def monitoring_selection(
    options: dict[str, str],
    version: str | None,
    slots: tuple[str | None, ...] | None,
    umu_inventory: RenderInventory | None = None,
) -> str | None:
    mode = options.get("mangohud_gpu_mode")
    if mode not in PCI_MODES:
        return None
    key = "gpu" if mode == "follow" else "mangohud_gpu"
    pci = options.get(key)
    if pci is None:
        raise ValueError(f"MangoHud {mode} monitoring requires an explicit {key} PCI address")
    status = monitoring_status(pci, version, slots, umu_inventory)
    if status.state != State.SUPPORTED:
        raise ValueError(f"MangoHud monitoring: {status.reason} ({status.state.value})")
    return pci


def pci_field(pci: str) -> str:
    if PCI_ADDRESS.fullmatch(pci) is None:
        raise ValueError("MangoHud requires a canonical PCI address")
    return "pci_dev=" + pci.replace(":", r"\:")


def label_field(label: str, pci: str) -> str:
    # gpu_text is tokenized a second time, without escape handling.
    cleaned = label.translate({ord(","): " ", ord(":"): " ", ord("+"): " plus ", ord("\\"): "/"})
    cleaned = "".join(character if character.isprintable() else " " for character in cleaned)
    # The upstream environment parser stores the unescaped value in a 256-byte buffer.
    bounded = " ".join(cleaned.split()).encode("utf-8", errors="replace")[:255]
    value = bounded.decode("utf-8", errors="ignore").rstrip() or f"PCI {pci.replace(':', '-')}"
    return "gpu_text=" + value.replace(";", r"\;").replace("=", r"\=")
