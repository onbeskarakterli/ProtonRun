"""Translate shared overlay settings for Gamescope's native MangoApp process."""

from collections.abc import Mapping

from protonrun.core.graphics import Capability, State
from protonrun.graphics import hud
from protonrun.graphics.components import Components
from protonrun.graphics.mango import INDEXED_MODES, MonitoringSelection

INDICATORS = {"mangoapp_fsr": "fsr", "mangoapp_resolution": "resolution"}
FLAG = "--mangoapp"
OPTION_NOTES = {
    "mangohud_fps": "Use the Gamescope frame cap",
    "mangohud_gpu_mode": "MangoApp supports Automatic and All GPUs",
    "mangohud_gpu": "Specific GPU selection is unavailable in MangoApp",
    "mangohud_gpu_name": "MangoApp cannot report the game's GPU name",
}


def enabled(options: Mapping[str, str]) -> bool:
    return options.get("gamescope") == options.get("mangohud") == "on"


def arguments(options: Mapping[str, str]) -> tuple[str, ...]:
    return (FLAG,) if enabled(options) else ()


def capability(available: Components, scope: Capability) -> Capability:
    if scope.state != State.SUPPORTED:
        return scope
    if available.mangoapp is None:
        return Capability(State.UNAVAILABLE, "MangoApp executable missing from PATH")
    if available.gamescope_options is None:
        return Capability(State.UNKNOWN, "Gamescope --help did not provide MangoApp evidence")
    if FLAG not in available.gamescope_options:
        return Capability(State.UNSUPPORTED, "Gamescope --help omits --mangoapp")
    return Capability(State.SUPPORTED, "MangoApp executable and Gamescope --mangoapp observed")


def capabilities(
    available: Components, scope: Capability, options: Mapping[str, str]
) -> dict[str, Capability]:
    status = capability(available, scope)
    result = dict.fromkeys(("mangoapp", *INDICATORS), status)
    if enabled(options):
        result.update(dict.fromkeys(("mangohud", *hud.MANGO_KEYS), status))
    return result


def check_conflicts(options: Mapping[str, str], occupied: set[str]) -> None:
    if not enabled(options):
        return
    if external := (hud.MANGO_EXTERNAL | {"DXVK_HUD", "MANGOHUD"}) & occupied:
        raise ValueError(f"MangoApp conflicts with external {min(external)}")
    if options.get("dxvk_hud", "off") != "off":
        raise ValueError("MangoApp conflicts with the DXVK HUD")
    if int(options.get("mangohud_fps", "0")) > 0:
        raise ValueError("MangoApp cannot apply mangohud_fps to the game; use gamescope_fps")
    if options.get("mangohud_gpu_mode") in INDEXED_MODES:
        raise ValueError("MangoApp telemetry does not support Follow or Specific GPU selection")
    if options.get("mangohud_gpu_name") == "on":
        raise ValueError("MangoApp cannot report the game's GPU name")


def configuration(
    options: dict[str, str], monitoring: MonitoringSelection | None
) -> dict[str, str]:
    if not enabled(options):
        return hud.mango_config(options, monitoring.index if monitoring else None)
    # Gamescope starts its own overlay. Disable Vulkan-layer injection in the game.
    values = hud.mango_config({"mangohud_preset": "basic"} | options, None)
    indicators = (
        f"{flag}={int(options.get(key, 'on') == 'on')}" for key, flag in INDICATORS.items()
    )
    values["MANGOHUD_CONFIG"] = ",".join((values["MANGOHUD_CONFIG"], *indicators))
    return values | {"MANGOHUD": "0"}
