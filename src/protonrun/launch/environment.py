"""Compose child environments without mutating os.environ."""

from collections.abc import Mapping

from protonrun.core.settings import Environment

EXACT = {
    "WINEPREFIX",
    "WINESERVER",
    "WINELOADER",
    "WINEDLLPATH",
    "WINEARCH",
    "GAMEID",
    "STORE",
    "RUNTIMEPATH",
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
    "LD_AUDIT",
    "PROTONPATH",
    "PYTHONHOME",
    "PYTHONPATH",
    "HOME",
    "XDG_DATA_HOME",
    "SteamAppId",
    "SteamGameId",
    "SteamOverlayGameId",
    "PATH",
}
PREFIXES = ("STEAM_COMPAT_", "UMU_", "PROTON_", "PRESSURE_VESSEL_")


def reserved(key: str) -> bool:
    return key in EXACT or key.startswith(PREFIXES)


def compose(
    host: Mapping[str, str], effective: Environment, requirements: dict[str, str]
) -> dict[str, str]:
    result = {
        key: value
        for key, value in host.items()
        if not reserved(key) or key in {"HOME", "XDG_DATA_HOME", "PATH"}
    }
    for key, value in effective.entries:
        if reserved(key):
            raise ValueError(f"Environment variable {key} is reserved for the launch backend")
        result[key] = value
    return result | requirements
