"""Bounded, read-only lookup of ProtonFixes' FSR 4 default DLL metadata."""

import json
import re
from functools import lru_cache
from urllib.request import urlopen

from protonrun.core.graphics import Capability, State

MANIFEST = "https://loathingkernel.github.io/proton-upscalers/manifest.json"
MIN_LITE = (4, 1, 2)


@lru_cache(maxsize=1)
def lite_dll() -> Capability:
    try:
        with urlopen(MANIFEST, timeout=2) as response:
            data = response.read(1024 * 1024 + 1)
        if len(data) <= 1024 * 1024:
            return manifest_default(json.loads(data)["fsr_40_drv"])
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return Capability(
        State.UNKNOWN, "Could not verify the manifest default; INT8 Lite needs DLL 4.1.2+"
    )


def manifest_default(entries: object) -> Capability:
    if not isinstance(entries, list) or any(
        not isinstance(item, dict) or type(item.get("is_dev_file")) is not bool for item in entries
    ):
        return Capability(State.UNKNOWN, "Unrecognized upstream FSR 4 manifest")
    stable = [item for item in entries if not item["is_dev_file"]]
    if not stable:
        return Capability(State.UNAVAILABLE, "The upstream manifest lists no stable FSR 4 DLL")
    # ProtonFixes selects the last non-development entry for the default.
    version = stable[-1].get("version")
    return lite_version(version)


def lite_version(version: object) -> Capability:
    if (
        not isinstance(version, str)
        or re.fullmatch(r"[0-9]{1,5}(\.[0-9]{1,5}){2,3}", version) is None
    ):
        return Capability(State.UNKNOWN, "The manifest default DLL version is unrecognized")
    parts = tuple(map(int, version.split(".")))
    if parts[:3] < MIN_LITE:
        return Capability(
            State.UNSUPPORTED, f"Manifest default DLL {version}; INT8 Lite needs 4.1.2+"
        )
    return Capability(
        State.SUPPORTED, f"Observed manifest default DLL {version}; loaded DLL unverified"
    )
