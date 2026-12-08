"""DXVK and MangoHud preset compilation for a single child process."""

import re

from protonrun.core.graphics import Capability, State
from protonrun.core.graphics_options import MANGO_ROWS
from protonrun.core.installations import Installation
from protonrun.graphics import mango

DXVK_PRESETS = {
    "off": "0",
    "fps": "fps",
    "basic": "fps,devinfo,gpuload",
    "performance": "fps,frametimes,gpuload,memory",
    "full": "full",
}
DXVK_STYLE = {"dxvk_hud_scale": "scale", "dxvk_hud_opacity": "opacity"}
MANGO_PRESETS = {
    "fps": ("fps",),
    "basic": ("fps", "cpu_stats", "gpu_stats"),
    "performance": ("fps", "frametime", "gpu_stats", "vram", "frame_timing"),
}
MANGO_DETAILS = {
    "fps": ("frametime",),
    "gpu_stats": ("gpu_temp", "gpu_core_clock", "gpu_power"),
    "cpu_stats": ("cpu_temp",),
}
MANGO_FIELDS = {
    "mangohud_position": "position",
    "mangohud_font_size": "font_size",
    "mangohud_opacity": "alpha",
    "mangohud_fps": "fps_limit",
    "mangohud_width": "width",
    "mangohud_spacing": "cellpadding_y",
}
MANGO_KEYS = (
    frozenset(MANGO_FIELDS)
    | mango.SHORTCUT_FIELDS.keys()
    | mango.MONITORING_KEYS
    | {"mangohud_preset", "mangohud_items", "mangohud_order", "mangohud_gpu_name"}
)
MANGO_EXTERNAL = {
    "MANGOHUD_CONFIG",
    "MANGOHUD_CONFIGFILE",
    "MANGOHUD_PRESETSFILE",
    "MANGOHUD_FPS_LIMIT",
}


def dxvk_hud(options: dict[str, str], installation: Installation) -> dict[str, str]:
    if not (options.keys() & {"dxvk_hud", "dxvk_hud_items", *DXVK_STYLE}):
        return {}
    hud = dxvk_items(options, installation)
    style = [f"{flag}={options[key]}" for key, flag in DXVK_STYLE.items() if key in options]
    return {"DXVK_HUD": ",".join((hud, *style))}


def dxvk_items(options: dict[str, str], installation: Installation) -> str:
    preset = options.get("dxvk_hud", "off")
    items = options.get("dxvk_hud_items")
    if preset == "custom" and items is None:
        raise ValueError("DXVK custom preset requires dxvk_hud_items")
    if items and "latency" in items.split(",") and installation.version != "GE-Proton11-17":
        raise ValueError("DXVK latency indicator is unverified for the selected build")
    return items if items is not None else DXVK_PRESETS[preset]


def mango_config(
    options: dict[str, str], pci: str | None, label: str | None = None
) -> dict[str, str]:
    if not MANGO_KEYS.intersection(options):
        return {}
    preset = options.get("mangohud_preset", "basic")
    items = options.get("mangohud_items")
    selected = mango_items(preset, items)
    defaults = {"mangohud_font_size": "18", "mangohud_spacing": "-0.10"}
    style = defaults | {key: value for key, value in options.items() if key in MANGO_FIELDS}
    fields = [f"{MANGO_FIELDS[key]}={value}" for key, value in style.items()]
    secondary = f"{int(style['mangohud_font_size']) * 2 / 3:.2f}".rstrip("0").rstrip(".")
    fields.append(f"font_size_secondary={secondary}")
    selector: tuple[str, ...] = (mango.pci_field(pci),) if pci is not None else ()
    name_row: tuple[str, ...] = ()
    if pci is not None and label is not None:
        options = options | {"mangohud_gpu_name": "off"}
        name_row = (mango.label_field(label, pci),)
    values = (
        "preset=-1",
        "legacy_layout=0",
        *mango_channels(options, selected, name_row),
        *fields,
        *mango.shortcuts(options),
        *selector,
    )
    return {"MANGOHUD_CONFIG": ",".join(values), "MANGOHUD_PRESETSFILE": "/dev/null"}


def mango_channels(
    options: dict[str, str], selected: tuple[str, ...], name_row: tuple[str, ...]
) -> tuple[str, ...]:
    enabled = set(selected)
    for row, details in MANGO_DETAILS.items():
        if enabled.intersection(details):
            enabled.add(row)
    # Override only MangoHud's enabled defaults. Other disabled rows are absent.
    default_on = ("fps", "frametime", "gpu_stats", "cpu_stats", "frame_timing")
    disabled = tuple(f"{item}=0" for item in default_on if item not in enabled)
    return (*disabled, *ordered_channels(options, enabled, name_row))


def ordered_channels(
    options: dict[str, str], enabled: set[str], name_row: tuple[str, ...]
) -> tuple[str, ...]:
    preferred = options["mangohud_order"].split(",") if "mangohud_order" in options else []
    order = dict.fromkeys((*preferred, *MANGO_ROWS))
    channels: list[str] = []
    for row in order:
        channels.extend(name_row if row == "gpu_stats" else ())
        if row in enabled:
            channels.append(f"{row}=1")
        channels.extend(f"{item}=1" for item in MANGO_DETAILS.get(row, ()) if item in enabled)
        if row == "gpu_stats" and "mangohud_gpu_name" in options:
            channels.append(f"gpu_name={int(options['mangohud_gpu_name'] == 'on')}")
    return tuple(channels)


def mango_items(preset: str, items: str | None) -> tuple[str, ...]:
    if items is not None:
        return tuple(items.split(","))
    if preset == "custom":
        raise ValueError("MangoHud custom preset requires mangohud_items")
    return MANGO_PRESETS[preset]


def check_overlays(options: dict[str, str], occupied: set[str]) -> None:
    dxvk = options.get("dxvk_hud", "off") != "off"
    mango = options.get("mangohud") == "on"
    if dxvk and mango and options.get("allow_dual_hud") != "on":
        raise ValueError("Both overlays require allow_dual_hud=on")
    check_external_overlays(dxvk, mango, options, occupied)


def check_external_overlays(
    dxvk: bool, mango: bool, options: dict[str, str], occupied: set[str]
) -> None:
    if dxvk and options.get("mangohud") != "off" and "MANGOHUD" in occupied:
        raise ValueError("DXVK HUD conflicts with external MANGOHUD")
    if mango and options.get("dxvk_hud") != "off" and "DXVK_HUD" in occupied:
        raise ValueError("MangoHud conflicts with external DXVK_HUD")
    if MANGO_KEYS.intersection(options) and (external := MANGO_EXTERNAL & occupied):
        raise ValueError(f"MangoHud customization conflicts with {min(external)}")


def check_limiters(options: dict[str, str], occupied: set[str]) -> None:
    limiters = ("dxvk_fps", "vkd3d_fps", "mangohud_fps", "gamescope_fps")
    active = {key for key in limiters if int(options.get(key, "0")) > 0}
    if len(active) > 1:
        raise ValueError("Enable only one typed FPS limiter")
    if not active:
        return
    check_external_limiters(active, occupied, mango_disabled=options.get("mangohud") == "off")
    if (
        "vkd3d_fps" not in active
        and options.get("mangohud") == "on"
        and options.get("gamescope") != "on"
        and not MANGO_KEYS.intersection(options)
    ):
        raise ValueError("FPS limiter with MangoHud requires explicit typed overlay configuration")


def check_external_limiters(active: set[str], occupied: set[str], *, mango_disabled: bool) -> None:
    if external := {"VKD3D_FRAME_RATE", "PROTON_FRAME_RATE"} & occupied:
        raise ValueError(f"Typed FPS limiter conflicts with {min(external)}")
    if not mango_disabled and "MANGOHUD_FPS_LIMIT" in occupied:
        raise ValueError("Typed FPS limiter conflicts with MANGOHUD_FPS_LIMIT")
    if active - {"dxvk_fps"} and occupied & {"DXVK_CONFIG", "DXVK_FRAME_RATE", "DXVK_CONFIG_FILE"}:
        raise ValueError("FPS limiter conflicts with external DXVK configuration")
    if (
        not mango_disabled
        and active - {"mangohud_fps"}
        and occupied & (MANGO_EXTERNAL | {"MANGOHUD"})
    ):
        raise ValueError("FPS limiter conflicts with external MangoHud configuration")


def mango_customization(available: Capability, version: str | None) -> Capability:
    if available.state != State.SUPPORTED:
        return available
    if version is not None and re.fullmatch(r"0\.8\.\d+", version):
        return available
    return Capability(State.UNKNOWN, "Typed MangoHud settings require a recognized 0.8 release")
