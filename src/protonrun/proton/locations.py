"""Conventional Proton search roots. Steam itself is optional."""

from collections.abc import Iterable
from pathlib import Path


def steam_roots(home: Path, xdg_data: Path) -> tuple[Path, ...]:
    return (xdg_data / "Steam", home / ".steam/steam", home / ".steam/root")


def search_roots(
    *, managed: Path, xdg_data: Path, home: Path, configured: Iterable[Path]
) -> tuple[Path, ...]:
    steam = tuple(
        root / directory
        for root in steam_roots(home, xdg_data)
        for directory in ("compatibilitytools.d", "steamapps/common")
    )
    return (*configured, managed, xdg_data / "proton", *steam)
