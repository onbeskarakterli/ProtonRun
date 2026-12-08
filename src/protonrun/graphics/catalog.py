"""Provider metadata for graphics controls in the CLI and future GUI."""

from dataclasses import asdict

from protonrun.core.graphics_options import MANGO_ROWS, OPTIONS
from protonrun.graphics.activation import dependencies
from protonrun.graphics.gamescope import GAMESCOPE_KEYS
from protonrun.graphics.hud import DXVK_STYLE, MANGO_KEYS
from protonrun.graphics.mango import MONITORING_KEYS, SHORTCUT_FIELDS
from protonrun.graphics.mangoapp import INDICATORS, OPTION_NOTES

DXVK_SOURCE = "https://github.com/doitsujin/dxvk/blob/ac01fcec0d7d0ecd526694bcf6bbe1dd51f4e7b6"
MANGO_SOURCE = "https://github.com/flightlessmango/MangoHud/blob/v0.8.4/data/MangoHud.conf"
SCOPE_SOURCE = "https://github.com/ValveSoftware/gamescope/blob/3.16.15/src/main.cpp"
PROTON_SOURCE = "https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/proton"
VKD3D_SOURCE = "https://github.com/HansKristian-Work/vkd3d-proton/blob/v3.2/README.md"
GUIDE = "https://github.com/onbeskarakterli/ProtonRun/blob/dev/docs/development-graphics.md"

# Rules describe provider prerequisites. The resolver applies them before launch.
REFERENCES = {
    "fsr4_model": (
        PROTON_SOURCE,
        "Native FSR 4 upgrade on; reviewed Wine override and model-specific GPU and DLL evidence",
        "External model settings; FP8 emulation requires the exact DXIL workaround value",
    ),
    "fsr4_indicator": (
        PROTON_SOURCE,
        "Native FSR 4 upgrade on and Proton's FSR watermark interface",
        "External FSR watermark controls",
    ),
    "fsr4_upgrade": (
        PROTON_SOURCE,
        "Native FSR 4 interface in the installed Proton and ProtonFixes; host and game eligibility separate",
        "External native FSR, model, DLL override or OptiScaler configuration",
    ),
    "dxvk_hud": (
        DXVK_SOURCE + "/src/dxvk/hud/dxvk_hud.cpp",
        "Reviewed bundled DXVK",
        "MangoHud requires explicit dual-overlay consent; conflicts with WineD3D",
    ),
    "dxvk_hud_items": (
        DXVK_SOURCE + "/src/dxvk/hud/dxvk_hud.cpp",
        "DXVK custom preset",
        "Latency is verified for GE-Proton11-17 only",
    ),
    "dxvk_fps": (
        DXVK_SOURCE + "/dxvk.conf",
        "Reviewed bundled DXVK",
        "Other FPS limiters and external DXVK configuration",
    ),
    "vkd3d_fps": (
        VKD3D_SOURCE + "#frame-rate-limit",
        "Reviewed bundled VKD3D-Proton; zero disables its positive override",
        "Other FPS limiters and external frame-rate configuration",
    ),
    "dxvk_gpl": (
        DXVK_SOURCE + "/dxvk.conf",
        "Reviewed DXVK; enabling needs the device extension",
        "External DXVK configuration and WineD3D",
    ),
    "dxvk_log": (
        DXVK_SOURCE + "/README.md",
        "Reviewed bundled DXVK",
        "External DXVK log level or path and WineD3D",
    ),
    "vkd3d_log": (
        VKD3D_SOURCE,
        "Reviewed bundled VKD3D-Proton",
        "External VKD3D debug level or log file",
    ),
    "vkd3d_cache": (VKD3D_SOURCE, "Reviewed bundled VKD3D-Proton", "External cache path"),
    "nvapi": (
        PROTON_SOURCE,
        "Expected NVAPI disable handler",
        "Explicit NVAPI enable, force or Reflex",
    ),
    "allow_dual_hud": (
        GUIDE,
        "Both typed overlays explicitly enabled",
        "External overlay settings",
    ),
    "gamescope": (
        SCOPE_SOURCE,
        "Nested display and hardware Vulkan",
        "See Gamescope combination matrix",
    ),
    "mangohud": (
        MANGO_SOURCE,
        "MangoHud executable and layer, or MangoApp and Gamescope --mangoapp",
        "External overlay settings or conflicting DXVK HUD",
    ),
    **{
        key: (DXVK_SOURCE + "/src/dxvk/hud/dxvk_hud.cpp", "Enabled DXVK HUD", "External DXVK_HUD")
        for key in DXVK_STYLE
    },
    **{
        key: (SCOPE_SOURCE, "MangoApp and Gamescope --mangoapp", "External overlay settings")
        for key in INDICATORS
    },
    **{
        key: (
            MANGO_SOURCE,
            "MangoHud on, observed host layer and reviewed 0.8 version",
            "External MangoHud configuration",
        )
        for key in MANGO_KEYS
    },
    **{
        key: (
            SCOPE_SOURCE,
            "Gamescope on with required switches and choice values advertised by --help",
            "Integer scaling conflicts with FSR/NIS; only one FPS limiter",
        )
        for key in GAMESCOPE_KEYS
    },
}
DEFAULT_REFERENCE = (
    GUIDE,
    "See launch-plan capability for the selected backend",
    "See graphics guide",
)


def provider_notes(key: str) -> dict[str, object]:
    if key == "mangohud_order":
        return {"default_order": tuple(MANGO_ROWS), "row_labels": MANGO_ROWS}
    if key in SHORTCUT_FIELDS:
        return {
            "upstream_default": SHORTCUT_FIELDS[key][1],
            "conflicts": "Other effective MangoHud shortcuts, including unchanged upstream defaults",
            **({"note": "Typed layouts pin one preset"} if key == "mangohud_toggle_preset" else {}),
        }
    if key == "mangohud_items":
        return {
            "requires": "MangoHud custom preset",
            "conflicts": "External MangoHud configuration",
        }
    if key in MONITORING_KEYS:
        return {
            "requires": "MangoHud on; Specific and Follow require MangoHud 0.8.4 and a unique DRM match",
            "backend_requirements": {
                "direct": "Live host DRM inventory",
                "umu": "MangoHud matches PCI inside UMU; --umu-drm-log is optional diagnostic evidence",
            },
            "conflicts": "External MangoHud configuration",
        }
    return {}


def catalog() -> dict[str, dict[str, object]]:
    entries = {}
    active = dependencies()
    for key, option in OPTIONS.items():
        source, requires, conflicts = REFERENCES.get(key, DEFAULT_REFERENCE)
        entries[key] = (
            asdict(option)
            | {
                "reset": "auto",
                "source": source,
                "requires": requires,
                "conflicts": conflicts,
                "active_when": active.get(key, {}),
            }
            | provider_notes(key)
            | ({"mangoapp_note": OPTION_NOTES[key]} if key in OPTION_NOTES else {})
        )
    return entries
