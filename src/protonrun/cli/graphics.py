"""Development-facing graphics inspection and option parsing."""

import json
import os
import sys
from collections.abc import Mapping
from dataclasses import asdict, replace
from pathlib import Path

from protonrun.core.commands import Command
from protonrun.core.graphics import GraphicsSettings, State
from protonrun.core.graphics_options import OPTIONS
from protonrun.core.installations import Installation
from protonrun.core.prefixes import PrefixPaths
from protonrun.core.settings import Backend, LaunchSettings
from protonrun.graphics import fsr4_models, gpu_choices, mango, mango_inventory, mangoapp
from protonrun.graphics.activation import active_options, inactive_keys
from protonrun.graphics.catalog import catalog
from protonrun.graphics.resolver import (
    GraphicsPlan,
    Host,
    component_status,
    observe,
    report,
    resolve,
)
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
    for gpu, choice in zip(host.gpus, gpu_choices.choices(host.gpus, host.vulkan), strict=True):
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
                "model": choice.model,
                "label": choice.label,
                "classification": choice.classification,
                "monitoring": monitoring_report(host, gpu.pci),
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


def monitoring_report(host: Host, pci: str) -> dict[str, object]:
    tool = component_status(host, "mangohud")
    return {
        backend.value: asdict(
            mango.monitoring_status(
                pci,
                host.components.mangohud_version,
                host.monitoring_slots,
                host.umu_monitoring if backend == Backend.UMU else None,
            )
            if tool.state == State.SUPPORTED
            else tool
        )
        for backend in Backend
    }


def select_monitor(settings: LaunchSettings, host: Host | None, label: str) -> LaunchSettings:
    if dict(settings.graphics.entries).get("mangohud") != "on":
        raise ValueError("--monitor-gpu requires MangoHud to be enabled")
    assert host is not None
    pci = gpu_choices.identity(label, gpu_choices.choices(host.gpus, host.vulkan))
    specific = GraphicsSettings((("mangohud_gpu_mode", "specific"), ("mangohud_gpu", pci)))
    return replace(settings, graphics=settings.graphics.override(specific))


def with_umu_evidence(host: Host | None, settings: LaunchSettings, path: Path) -> Host:
    if settings.backend != Backend.UMU or host is None:
        raise ValueError("--umu-drm-log requires a UMU launch with MangoHud enabled")
    if active_options(settings.graphics).get("mangohud") != "on":
        raise ValueError("--umu-drm-log requires MangoHud to be enabled")
    return replace(host, umu_monitoring=mango_inventory.read_umu_log(path))


def recheck_monitoring(graphics: GraphicsPlan) -> None:
    if graphics.monitoring is None:
        return
    status = mango.pci_status(
        graphics.monitoring, mango_inventory.inventory(), "the host MangoHud DRM inventory"
    )
    if status.state != State.SUPPORTED:
        raise ValueError(f"MangoHud monitoring changed during launch preparation: {status.reason}")


def show_hardware(environment: Mapping[str, str]) -> None:
    print(json.dumps(hardware_report(observe(environment, detailed=True)), indent=2))


def show_catalog() -> None:
    print(json.dumps(catalog(), indent=2))


def observe_for_launch(
    settings: LaunchSettings, *, report_host: bool, named_monitor: bool = False
) -> Host | None:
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
    return observe(
        os.environ,
        detailed=preferences.get("dxvk_gpl") == "on" or fsr4_models.MODEL in preferences,
        versions=launch_probes(preferences, tools, named_monitor),
        enabled_tools=tools,
    )


def launch_probes(
    preferences: dict[str, str], tools: frozenset[str], named_monitor: bool
) -> frozenset[str]:
    return frozenset(
        component
        for component in tools
        if any(key.startswith(component + "_") for key in preferences)
        or (component == "mangohud" and named_monitor)
        or (component == "gamescope" and mangoapp.enabled(preferences))
    )


def plan(
    environment: Mapping[str, str],
    installation: Installation,
    settings: LaunchSettings,
    host: Host | None,
) -> GraphicsPlan:
    if host is None:
        return GraphicsPlan()
    effective = dict(environment) | dict(settings.environment.entries)
    return resolve(
        host,
        installation,
        settings.backend,
        settings.graphics,
        set(effective),
        dxil=effective.get(fsr4_models.DXIL),
        disabled_extensions=effective.get(fsr4_models.DISABLED_EXTENSIONS, ""),
    )


def wrap(command: Command, graphics: GraphicsPlan) -> Command:
    return replace(command, arguments=(*graphics.wrappers, *command.arguments))


def show_warnings(graphics: GraphicsPlan) -> None:
    for warning in graphics.warnings:
        print(f"protonrun: {warning}", file=sys.stderr)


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
                "graphics_warnings": graphics.warnings,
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
                    for name, value in report(
                        host,
                        installation,
                        settings.backend,
                        active_options(settings.graphics),
                        disabled_extensions=command.environment.get(
                            fsr4_models.DISABLED_EXTENSIONS, ""
                        ),
                    ).items()
                },
                "host": hardware_report(host),
            },
            indent=2,
        )
    )
