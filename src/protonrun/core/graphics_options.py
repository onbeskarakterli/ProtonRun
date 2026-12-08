"""Graphics controls shared by settings validation and presentation."""

import re
from dataclasses import dataclass
from decimal import Decimal

MONITORING = "Monitoring and HUD"
DISPLAY = "Display and Window"
PERFORMANCE = "Performance"
COMPATIBILITY = "Graphics Compatibility"
SYNC = "Synchronization"
DIAGNOSTICS = "Advanced and Diagnostics"
PCI_ADDRESS = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")
DXVK_INDICATORS = (
    "fps",
    "frametimes",
    "devinfo",
    "gpuload",
    "memory",
    "drawcalls",
    "submissions",
    "pipelines",
    "compiler",
    "descriptors",
    "version",
    "allocations",
    "cs",
    "latency",
)
MANGO_INDICATORS = (
    "fps",
    "frametime",
    "cpu_stats",
    "cpu_temp",
    "gpu_stats",
    "gpu_temp",
    "gpu_core_clock",
    "gpu_power",
    "vram",
    "ram",
    "frame_timing",
)
MANGO_ROWS = {
    "fps": "FPS",
    "gpu_stats": "GPU",
    "vram": "VRAM",
    "cpu_stats": "CPU",
    "ram": "RAM",
    "frame_timing": "Frametime graph",
}


@dataclass(frozen=True)
class Option:
    category: str
    label: str
    control: str
    values: tuple[str, ...] = ()
    bounds: tuple[str, str] | None = None
    default: str = "auto"

    def accepts(self, value: str) -> bool:
        if value == "auto":
            return True
        if self.control in {"multi", "order"}:
            items = value.split(",")
            return len(items) == len(set(items)) and all(item in self.values for item in items)
        if self.control == "pci":
            return PCI_ADDRESS.fullmatch(value) is not None
        if self.control == "resolution":
            return resolution(value)
        if self.bounds is not None:
            return number(value, self.control, self.bounds)
        return value in self.values


def number(value: str, control: str, bounds: tuple[str, str]) -> bool:
    pattern = r"[0-9]{1,5}" if control == "integer" else r"-?[0-9]{1,5}(?:\.[0-9]{1,4})?"
    if re.fullmatch(pattern, value) is None:
        return False
    return Decimal(bounds[0]) <= Decimal(value) <= Decimal(bounds[1])


def resolution(value: str) -> bool:
    width, separator, height = value.partition("x")
    return bool(separator) and all(
        number(item, "integer", ("200", "16384")) for item in (width, height)
    )


ON_OFF = ("on", "off")
SHORTCUTS = tuple(
    f"{modifier}+F{key}" for modifier in ("Shift_R", "Control_R", "Alt_R") for key in range(1, 13)
)

OPTIONS = {
    "gpu": Option(COMPATIBILITY, "GPU PCI address", "pci"),
    "wayland": Option(DISPLAY, "Native Wayland", "switch", ON_OFF),
    "hdr": Option(DISPLAY, "HDR (experimental)", "choice", ("experimental", "off")),
    "dxvk_hud": Option(
        MONITORING,
        "DXVK HUD preset",
        "choice",
        ("off", "fps", "basic", "performance", "full", "custom"),
        default="off",
    ),
    "dxvk_hud_items": Option(MONITORING, "DXVK custom indicators", "multi", DXVK_INDICATORS),
    "dxvk_hud_scale": Option(MONITORING, "DXVK HUD scale", "decimal", bounds=("0.25", "4")),
    "dxvk_hud_opacity": Option(MONITORING, "DXVK HUD opacity", "decimal", bounds=("0.1", "1")),
    "dxvk_fps": Option(PERFORMANCE, "DXVK frame cap", "integer", bounds=("0", "1000")),
    "fsr4_upgrade": Option(
        COMPATIBILITY, "Native Proton FSR 4 upgrade", "switch", ON_OFF, default="off"
    ),
    "fsr4_model": Option(
        COMPATIBILITY, "FSR 4 model", "choice", ("auto", "fp8", "int8", "int8_lite", "int8_rdna2")
    ),
    "fsr4_indicator": Option(
        DIAGNOSTICS, "Proton FSR 4 indicator", "switch", ON_OFF, default="off"
    ),
    "vkd3d_fps": Option(PERFORMANCE, "VKD3D frame cap", "integer", bounds=("0", "1000")),
    "dxvk_gpl": Option(PERFORMANCE, "DXVK graphics pipeline library override", "choice", ON_OFF),
    "dxvk_log": Option(
        DIAGNOSTICS,
        "DXVK diagnostic verbosity",
        "choice",
        ("none", "error", "warn", "info", "debug"),
    ),
    "vkd3d_log": Option(
        DIAGNOSTICS,
        "VKD3D-Proton diagnostic verbosity",
        "choice",
        ("none", "err", "info", "fixme", "warn", "trace"),
    ),
    "vkd3d_cache": Option(PERFORMANCE, "VKD3D-Proton internal cache", "choice", ("off",)),
    "wined3d": Option(COMPATIBILITY, "WineD3D fallback", "switch", ON_OFF),
    "nvapi": Option(COMPATIBILITY, "Disable NVAPI", "choice", ("off",)),
    "esync": Option(SYNC, "Disable Esync", "choice", ("off",)),
    "fsync": Option(SYNC, "Disable Fsync", "choice", ("off",)),
    "ntsync": Option(SYNC, "Disable NTSync", "choice", ("off",)),
    "shader_cache": Option(PERFORMANCE, "Mesa shader cache", "switch", ON_OFF),
    "mangohud": Option(MONITORING, "MangoHud overlay", "switch", ON_OFF),
    "mangoapp_fsr": Option(MONITORING, "MangoApp FSR status", "switch", ON_OFF),
    "mangoapp_resolution": Option(MONITORING, "MangoApp overlay resolution", "switch", ON_OFF),
    "mangohud_preset": Option(
        MONITORING, "MangoHud preset", "choice", ("fps", "basic", "performance", "custom")
    ),
    "mangohud_items": Option(MONITORING, "MangoHud indicators", "multi", MANGO_INDICATORS),
    "mangohud_order": Option(MONITORING, "MangoHud row order", "order", tuple(MANGO_ROWS)),
    "mangohud_width": Option(MONITORING, "MangoHud width", "integer", bounds=("0", "4096")),
    "mangohud_spacing": Option(MONITORING, "MangoHud row spacing", "decimal", bounds=("-0.2", "1")),
    "mangohud_position": Option(
        MONITORING,
        "MangoHud position",
        "choice",
        (
            "top-left",
            "top-right",
            "bottom-left",
            "bottom-right",
            "top-center",
            "bottom-center",
            "middle-left",
            "middle-right",
        ),
    ),
    "mangohud_font_size": Option(MONITORING, "MangoHud font size", "integer", bounds=("8", "96")),
    "mangohud_opacity": Option(MONITORING, "MangoHud opacity", "decimal", bounds=("0", "1")),
    "mangohud_fps": Option(PERFORMANCE, "MangoHud frame cap", "integer", bounds=("0", "1000")),
    "mangohud_toggle": Option(MONITORING, "MangoHud visibility shortcut", "shortcut", SHORTCUTS),
    "mangohud_toggle_preset": Option(MONITORING, "MangoHud preset shortcut", "shortcut", SHORTCUTS),
    "mangohud_toggle_position": Option(
        MONITORING, "MangoHud position shortcut", "shortcut", SHORTCUTS
    ),
    "mangohud_gpu_mode": Option(
        MONITORING, "MangoHud monitoring GPU mode", "choice", ("follow", "specific", "all")
    ),
    "mangohud_gpu": Option(MONITORING, "MangoHud monitoring PCI address", "pci"),
    "mangohud_gpu_name": Option(MONITORING, "MangoHud GPU name indicator", "switch", ON_OFF),
    "allow_dual_hud": Option(
        MONITORING, "Allow both explicitly enabled overlays", "choice", ("on",)
    ),
    "gamemode": Option(PERFORMANCE, "GameMode", "switch", ON_OFF),
    "gamescope": Option(DISPLAY, "Gamescope", "switch", ON_OFF),
    "gamescope_internal": Option(
        DISPLAY, "Gamescope internal resolution", "resolution", bounds=("200", "16384")
    ),
    "gamescope_output": Option(
        DISPLAY, "Gamescope output resolution", "resolution", bounds=("200", "16384")
    ),
    "gamescope_refresh": Option(
        DISPLAY, "Gamescope nested refresh", "integer", bounds=("1", "1000")
    ),
    "gamescope_fps": Option(PERFORMANCE, "Gamescope frame cap", "integer", bounds=("0", "1000")),
    "gamescope_window": Option(
        DISPLAY, "Gamescope window mode", "choice", ("windowed", "fullscreen", "borderless")
    ),
    "gamescope_scaler": Option(
        DISPLAY, "Gamescope scaling mode", "choice", ("integer", "fit", "fill", "stretch")
    ),
    "gamescope_filter": Option(
        DISPLAY, "Gamescope spatial filter", "choice", ("linear", "nearest", "fsr", "nis", "pixel")
    ),
    "gamescope_cursor_delay": Option(
        DISPLAY, "Gamescope cursor hide delay (ms)", "integer", bounds=("0", "60000")
    ),
    "gamescope_cursor_grab": Option(
        DISPLAY, "Force Gamescope relative cursor grab", "choice", ("on",)
    ),
}
