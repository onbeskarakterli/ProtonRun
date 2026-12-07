"""Read-only inventory of concrete Proton installations."""

import os
import re
from collections.abc import Iterable
from hashlib import sha256
from pathlib import Path

from protonrun.core.installations import Installation
from protonrun.core.settings import Backend, ProtonSelection

VERSION = re.compile(
    r"(?:GE-Proton|UMU-Proton|Proton)[- ]?(\d+(?:[.-]\d+)*)(?:-[A-Za-z0-9.-]+)?", re.I
)
PREFIX_VERSION = re.compile(rb'^CURRENT_PREFIX_VERSION\s*=\s*["\']([0-9.]+-[0-9]+)["\']', re.M)
MANIFEST_COMMAND = re.compile(r'"commandline"\s+"/proton %verb%"')
MANIFEST_RUNTIME = re.compile(r'"require_tool_appid"\s+"(1391110|1628350|4183110)"')
DIRECT_CONTRACT = (
    b"STEAM_COMPAT_DATA_PATH",
    b"STEAM_COMPAT_CLIENT_INSTALL_PATH",
    b"waitforexitandrun",
)


def runnable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def read_small(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        contents = stream.read(limit + 1)
    if len(contents) > limit:
        raise ValueError(f"Oversized Proton metadata: {path.name}")
    return contents


def runtime_present(root: Path) -> bool:
    files = root / "files"
    regular = files / "bin"
    wine = regular / "wine"
    if not (wine.exists() or wine.is_symlink()):
        wow64 = files / "bin-wow64"
        return all(runnable(wow64 / name) for name in ("wine", "wineserver"))
    if not runnable(wine) or not runnable(regular / "wineserver"):
        return False

    wine64 = regular / "wine64"
    if wine64.exists() or wine64.is_symlink():
        return runnable(wine64)
    # Unified WoW64 puts its Wine libraries and shared data under files/.
    return (files / "lib/wine").is_dir() and (files / "share/wine").is_dir()


def backends(root: Path, source: bytes) -> frozenset[Backend]:
    # The checked upstream entry points can write into these layouts.
    if any((root / name).exists() for name in ("dist", "steampipe_fixups.json")):
        return frozenset()
    if not (root / "files/share/default_pfx/system.reg").is_file():
        return frozenset()
    result = set()
    if all(marker in source for marker in DIRECT_CONTRACT):
        result.add(Backend.DIRECT)
    manifest_path = root / "toolmanifest.vdf"
    if manifest_path.is_file():
        manifest = read_small(manifest_path, 8192).decode("utf-8")
        if MANIFEST_COMMAND.search(manifest) and MANIFEST_RUNTIME.search(manifest):
            result.add(Backend.UMU)
    return frozenset(result)


def validate_installation(root: Path) -> Installation:
    root = root.resolve(strict=True)
    if not runnable(root / "proton") or not runtime_present(root):
        raise ValueError("Proton needs an executable entry point and installed Wine runtime")
    metadata = read_small(root / "version", 4096)
    stamp, separator, label = metadata.decode("utf-8").strip().partition(" ")
    version = VERSION.fullmatch(label)
    if not separator or not stamp.isascii() or not stamp.isdecimal() or version is None:
        raise ValueError(
            "Unsupported Proton version metadata (expected timestamp and numbered build)"
        )
    source = read_small(root / "proton", 1024 * 1024)
    prefix = PREFIX_VERSION.search(source)
    if not source.startswith(b"#!") or prefix is None:
        raise ValueError("Unsupported Proton entry point or unknown prefix schema")
    return Installation(
        root,
        label,
        build_identity(root, metadata, source),
        tuple(map(int, re.split("[.-]", version[1]))),
        prefix[1].decode("ascii"),
        backends(root, source),
    )


def build_identity(root: Path, metadata: bytes, source: bytes) -> str:
    digest = sha256(metadata + b"\0" + source)
    for name in ("files/bin/wineserver", "files/bin-wow64/wineserver", "toolmanifest.vdf"):
        component = root / name
        if component.is_file():
            info = component.stat()
            digest.update(
                f"{name}:{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}".encode()
            )
    return digest.hexdigest()


def candidates(root: Path) -> Iterable[Path]:
    if not root.is_dir():
        return ()
    if (root / "proton").exists():
        return (root,)
    return sorted(item for item in root.iterdir() if item.is_dir() and (item / "proton").exists())


def discover(roots: Iterable[Path]) -> tuple[Installation, ...]:
    found: dict[str, Installation] = {}
    for root in roots:
        try:
            available = candidates(root)
        except OSError:
            continue
        for path in available:
            try:
                item = validate_installation(path)
            except (OSError, ValueError, RuntimeError):
                continue
            found.setdefault(item.identity, item)
    return tuple(found.values())


def select(
    installations: Iterable[Installation], selection: ProtonSelection, backend: Backend
) -> Installation:
    choices = tuple(installations)
    pin = selection.version
    if pin is not None:
        return select_pin(choices, pin, backend)
    compatible = [item for item in choices if backend in item.backends]
    if not compatible:
        raise ValueError(
            f"No compatible Proton installation for {backend.value}; check search roots"
        )
    return max(
        compatible, key=lambda item: (item.order, not item.version.lower().startswith("ge-"))
    )


def select_pin(choices: tuple[Installation, ...], pin: str, backend: Backend) -> Installation:
    exact = [item for item in choices if item.identity == pin]
    matches = exact or [item for item in choices if item.version == pin]
    if len(matches) != 1:
        raise ValueError(
            "Pinned Proton is missing or ambiguous; select its absolute installation path"
        )
    item = matches[0]
    if backend not in item.backends:
        raise ValueError(
            f"Pinned Proton is incompatible with {backend.value}; verify its runtime layout"
        )
    return item
