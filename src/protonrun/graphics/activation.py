"""Shared activation dependencies for runtime resolution and control metadata."""

from protonrun.core.graphics import GraphicsSettings
from protonrun.core.graphics_options import OPTIONS
from protonrun.graphics import fsr4, fsr4_models, gamescope, hud, mangoapp


def dependencies() -> dict[str, dict[str, tuple[str, ...]]]:
    active: dict[str, dict[str, tuple[str, ...]]] = {
        key: {"mangohud": ("on",)} for key in hud.MANGO_KEYS
    }
    active.update({key: {"gamescope": ("on",)} for key in gamescope.GAMESCOPE_KEYS})
    active.update({key: {"mangohud": ("on",), "gamescope": ("on",)} for key in mangoapp.INDICATORS})
    enabled_huds = tuple(value for value in OPTIONS["dxvk_hud"].values if value != "off")
    active.update({key: {"dxvk_hud": enabled_huds} for key in hud.DXVK_STYLE})
    active["dxvk_hud_items"] = {"dxvk_hud": ("custom",)}
    active["mangohud_items"]["mangohud_preset"] = ("custom",)
    active["mangohud_gpu"]["mangohud_gpu_mode"] = ("specific",)
    active["allow_dual_hud"] = {"dxvk_hud": enabled_huds, "mangohud": ("on",)}
    for key in (fsr4_models.MODEL, fsr4_models.INDICATOR):
        active[key] = {fsr4.OPTION: ("on",)}
    return active


def inactive_keys(settings: GraphicsSettings) -> frozenset[str]:
    preferences = dict(settings.entries)
    rules = dependencies()
    return frozenset(
        key
        for key in preferences
        if any(
            preferences.get(parent, "auto") not in values
            for parent, values in rules.get(key, {}).items()
        )
    )


def active_options(settings: GraphicsSettings) -> dict[str, str]:
    inactive = inactive_keys(settings)
    return {
        key: value
        for key, value in settings.entries
        if value != "auto" and key not in inactive and (key != fsr4.OPTION or value == "on")
    }
