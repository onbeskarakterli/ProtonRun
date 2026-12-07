"""Development-facing graphics inspection and option parsing."""

import json
import os
from collections.abc import Mapping
from dataclasses import asdict, replace

from protonrun.core.commands import Command
from protonrun.core.graphics import GraphicsSettings
from protonrun.core.graphics_options import OPTIONS
from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import LaunchSettings
from protonrun.graphics.activation import active_options, inactive_keys
from protonrun.graphics.catalog import catalog
from protonrun.graphics.resolver import GraphicsPlan, Host, observe, report, resolve
from protonrun.graphics.selection import physical_device, selection


def overrides(entries: list[str]) -> GraphicsSettings:
    pairs = []
    for entry in entries:
        name, separator, value = entry.partition("=")
        if not separator:
            raise ValueError("--graphics expects OPTION=VALUE")
        pairs.append((name, value))
    return GraphicsSettings(tuple(pairs))


def hardware_report(host: Host) -> dict[str, object]:
    devices = []
    for gpu in host.gpus:
        physical = physical_device(gpu, host.gpus, host.vulkan)
        capability, _ = selection(gpu.pci, host.gpus, host.vulkan)
        devices.append(
            asdict(gpu)
            | {
                "architecture_evidence": "inferred from amdgpu GC IP"
                if gpu.architecture
                else "unknown",
                "device_type": physical.kind if physical else None,
                "selection": asdict(capability),
            }
        )
    return {
        "gpus": devices,
        "vulkan": asdict(host.vulkan)
        | {
            "hardware": asdict(host.vulkan.hardware),
            "devices": [
                asdict(device) | {"acceleration": device.acceleration}
                for device in host.vulkan.devices
            ],
        },
        "display": asdict(host.display),
        "components": asdict(host.components),
        "ntsync_device_node": host.ntsync_node,
    }


def show_hardware(environment: Mapping[str, str]) -> None:
    print(json.dumps(hardware_report(observe(environment, detailed=True)), indent=2))


def show_catalog() -> None:
    print(json.dumps(catalog(), indent=2))


def observe_for_launch(settings: LaunchSettings, *, report_host: bool) -> Host | None:
    if report_host:
        return observe(os.environ, detailed=True)
    preferences = active_options(settings.graphics)
    if not preferences:
        return None
    tools = frozenset(
        component
        for component in ("gamescope", "mangohud", "gamemode")
        if preferences.get(component) == "on"
    )
    versions = frozenset(
        component
        for component in tools
        if any(key.startswith(component + "_") for key in preferences)
    )
    return observe(
        os.environ,
        detailed=preferences.get("dxvk_gpl") == "on",
        versions=versions,
        enabled_tools=tools,
    )


def plan(
    environment: Mapping[str, str],
    installation: Installation,
    settings: LaunchSettings,
    host: Host | None,
) -> GraphicsPlan:
    if host is None:
        return GraphicsPlan()
    return resolve(
        host,
        installation,
        settings.backend,
        settings.graphics,
        set(environment) | {name for name, _ in settings.environment.entries},
    )


def wrap(command: Command, graphics: GraphicsPlan) -> Command:
    return replace(command, arguments=(*graphics.wrappers, *command.arguments))


def show_plan(
    host: Host,
    installation: Installation,
    settings: LaunchSettings,
    command: Command,
    graphics: GraphicsPlan,
    paths: PrefixPaths,
) -> None:
    effective = {key: option.default for key, option in OPTIONS.items()} | dict(
        settings.graphics.entries
    )
    print(
        json.dumps(
            {
                "backend": settings.backend.value,
                "proton": installation.version,
                "proton_path": str(installation.root),
                "entry_point": command.arguments[len(graphics.wrappers)],
                "wrappers": graphics.wrappers,
                "working_directory": str(command.directory),
                "compatibility_root": str(paths.compatibility_root),
                "wine_prefix": str(paths.wine_prefix),
                "graphics": effective,
                "inactive_graphics_options": sorted(inactive_keys(settings.graphics)),
                "selected_gpu": effective["gpu"],
                "environment_names": sorted(command.environment),
                "graphics_environment_names": sorted(
                    name for name, _ in graphics.environment.entries
                ),
                "capabilities": {
                    name: asdict(value)
                    for name, value in report(host, installation, settings.backend).items()
                },
                "host": hardware_report(host),
            },
            indent=2,
        )
    )
