"""Resolve graphics preferences against observations before a launch."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.installations import Installation
from protonrun.core.settings import Backend, Environment
from protonrun.graphics import (
    fsr4,
    fsr4_models,
    gamescope,
    gpu_choices,
    hud,
    mango,
    mango_inventory,
    mangoapp,
    translation,
)
from protonrun.graphics.activation import active_options
from protonrun.graphics.components import MANGOHUD_LAYERS, Components, components
from protonrun.graphics.contracts import COMPONENT_OPTIONS, PROTON_OPTIONS, contracts, proton_value
from protonrun.graphics.display import Display, display
from protonrun.graphics.hardware import Gpu, inventory
from protonrun.graphics.selection import MESA_DRIVERS, physical_device, selection
from protonrun.graphics.vulkan import PhysicalDevice, Vulkan, probe

GPU_KEYS = {
    "DRI_PRIME",
    "__NV_PRIME_RENDER_OFFLOAD",
    "__GLX_VENDOR_LIBRARY_NAME",
    "__VK_LAYER_NV_optimus",
    "__NV_PRIME_RENDER_OFFLOAD_PROVIDER",
    "VK_DRIVER_FILES",
    "VK_ICD_FILENAMES",
    "VK_ADD_DRIVER_FILES",
    "MESA_VK_DEVICE_SELECT",
    "MESA_VK_DEVICE_SELECT_FORCE_DEFAULT_DEVICE",
    "DXVK_FILTER_DEVICE_NAME",
    "VKD3D_FILTER_DEVICE_NAME",
}
ALIASES = {
    "gpu": GPU_KEYS,
    fsr4.OPTION: fsr4.CONFLICTS,
    fsr4_models.INDICATOR: {"PROTON_FSR4_INDICATOR", "FSR_WATERMARK", "FSR_FG_WATERMARK"},
    "dxvk_fps": {"DXVK_FRAME_RATE", "DXVK_CONFIG_FILE"},
    "vkd3d_fps": {"VKD3D_FRAME_RATE", "PROTON_FRAME_RATE", "DXVK_FRAME_RATE"},
    "dxvk_gpl": {"DXVK_CONFIG_FILE"},
    "vkd3d_log": {"VKD3D_LOG_FILE"},
    "nvapi": {"PROTON_FORCE_NVAPI", "PROTON_ENABLE_NVAPI", "DXVK_NVAPI_VKREFLEX"},
    "gamescope": {"MANGOHUD"},
    "hdr": {
        "PROTON_USE_HDR",
        "PROTON_FORCE_HDR",
        "DXVK_HDR",
        "DXVK_NO_HDR",
        "WAYLANDDRV_FORCE_HDR",
    },
    "wined3d": {"PROTON_USE_WINED3D11"},
    "wayland": {"WINE_WAYLAND", "WAYLANDDRV_FORCE_HDR"},
    "esync": {"WINEESYNC"},
    "fsync": {"WINEFSYNC"},
    "ntsync": {"WINENTSYNC"},
    "gamemode": {"GAMEMODERUNEXEC"},
    "mangohud": {"MANGOHUD"},
}
COMPONENTS = ("mangohud", "gamemode", "gamescope")


@dataclass(frozen=True)
class Host:
    gpus: tuple[Gpu, ...]
    vulkan: Vulkan
    display: Display
    components: Components
    ntsync_node: bool = False
    monitoring_slots: tuple[str | None, ...] | None = None
    umu_monitoring: mango_inventory.RenderInventory | None = None


@dataclass(frozen=True)
class GraphicsPlan:
    environment: Environment = Environment()
    wrappers: tuple[str, ...] = ()
    monitoring: str | None = None
    warnings: tuple[str, ...] = ()


def observe(
    host: Mapping[str, str],
    *,
    detailed: bool = False,
    versions: bool | frozenset[str] | None = None,
    enabled_tools: frozenset[str] | None = None,
) -> Host:
    path = host.get("PATH", "")
    return Host(
        inventory(),
        probe(path, detailed=detailed),
        display(host),
        components(
            path, versions=detailed if versions is None else versions, enabled_tools=enabled_tools
        ),
        Path("/dev/ntsync").is_char_device(),
        mango_inventory.inventory()
        if enabled_tools is None or "mangohud" in enabled_tools
        else None,
    )


def report(
    host: Host,
    installation: Installation,
    backend: Backend,
    options: Mapping[str, str] | None = None,
    *,
    disabled_extensions: str = "",
) -> dict[str, Capability]:
    result = contracts(installation)
    if host.display.wayland.state != State.SUPPORTED and result["wayland"].state == State.SUPPORTED:
        result["wayland"] = host.display.wayland
    if result["hdr"].state == State.SUPPORTED:
        result["hdr"] = host.display.hdr
    hardware = host.vulkan.hardware
    if hardware.state != State.SUPPORTED:
        for option in COMPONENT_OPTIONS:
            if result[option].state == State.SUPPORTED:
                result[option] = hardware
    result["shader_cache"] = mesa_cache_status(host, None)
    if backend == Backend.UMU:
        result["gamescope_gamemode"] = Capability(
            State.UNSUPPORTED, "UMU 1.4.4 clears GameMode preload inside Gamescope"
        )
    result.update(integration_status(host))
    preferences = options or {}
    result.update(
        fsr4.decisions(
            installation,
            backend,
            host.vulkan,
            host.gpus,
            selected_devices(host, preferences.get("gpu")),
            preferences,
            disabled_extensions,
        )
    )
    result.update(mangoapp.capabilities(host.components, result["gamescope"], preferences))
    result["backend"] = (
        Capability(State.SUPPORTED, f"Installation advertises {backend.value}")
        if backend in installation.backends
        else Capability(State.UNSUPPORTED, f"Installation is incompatible with {backend.value}")
    )
    return result


def integration_status(host: Host) -> dict[str, Capability]:
    result = {name: component_status(host, name) for name in COMPONENTS}
    scope = result["gamescope"]
    return (
        result
        | dict.fromkeys(
            hud.MANGO_KEYS,
            hud.mango_customization(result["mangohud"], host.components.mangohud_version),
        )
        | {key: gamescope_option(host, scope, key) for key in gamescope.GAMESCOPE_KEYS}
    )


def gamescope_option(
    host: Host, base: Capability, key: str, value: str | None = None
) -> Capability:
    if base.state != State.SUPPORTED:
        return base
    return gamescope.advanced_status(host.components.gamescope_options, key, value)


def component_status(host: Host, name: str) -> Capability:
    if getattr(host.components, name) is None:
        return Capability(State.UNAVAILABLE, f"{name} executable missing from PATH")
    if name == "gamescope":
        return gamescope_status(host)
    if name == "mangohud":
        if not MANGOHUD_LAYERS.intersection(host.vulkan.layers):
            return Capability(State.UNKNOWN, "MangoHud Vulkan layer is unverified on host")
        return Capability(
            State.SUPPORTED, "MangoHud layer observed on host; UMU container visibility unverified"
        )
    return Capability(State.SUPPORTED, "Host integration entry point detected; launch unverified")


def gamescope_status(host: Host) -> Capability:
    if host.vulkan.hardware.state != State.SUPPORTED:
        return host.vulkan.hardware
    if host.display.wayland.state != State.SUPPORTED and not host.display.x11_endpoint_indicated:
        return Capability(State.UNKNOWN, "Gamescope nested display endpoint is unverified")
    return Capability(State.SUPPORTED, "Nested Gamescope prerequisites observed; launch unverified")


def check_conflicts(options: dict[str, str], occupied: set[str], backend: Backend) -> None:
    if backend == Backend.UMU and options.get("gamescope") == options.get("gamemode") == "on":
        raise ValueError("UMU clears GameMode preload inside Gamescope")
    for key in options:
        conflicting = ALIASES.get(key, set()) & occupied
        if conflicting:
            raise ValueError(f"{key} conflicts with environment variable {min(conflicting)}")
    check_graphics_combination(options)
    mangoapp.check_conflicts(options, occupied)
    hud.check_overlays(options, occupied)
    hud.check_limiters(options, occupied)


def check_graphics_combination(options: dict[str, str]) -> None:
    if options.get("gamescope") == "on" and (
        options.get("wayland") == "on" or "gpu" in options or options.get("hdr") == "experimental"
    ):
        raise ValueError("Gamescope with native Wayland, typed GPU selection or HDR is unverified")
    if options.get("wined3d") == "on" and incompatible_with_wined3d(options):
        raise ValueError(
            "WineD3D conflicts with the DXVK HUD, performance options or experimental HDR"
        )


def incompatible_with_wined3d(options: dict[str, str]) -> bool:
    return (
        options.get("dxvk_hud", "off") != "off"
        or bool(options.keys() & {"dxvk_fps", "dxvk_gpl", "dxvk_log"})
        or options.get("hdr") == "experimental"
    )


def option_status(
    host: Host,
    decisions: dict[str, Capability],
    installation: Installation,
    options: dict[str, str],
    key: str,
    value: str,
) -> Capability:
    if key in gamescope.GAMESCOPE_KEYS:
        return gamescope_option(host, decisions["gamescope"], key, value)
    if key == "allow_dual_hud":
        return Capability(State.SUPPORTED, "Both overlays explicitly authorized")
    if key == "dxvk_gpl" and value == "on" and decisions[key].state == State.SUPPORTED:
        return pipeline_library_status(host, options.get("gpu"))
    if key == "shader_cache":
        return mesa_cache_status(host, options.get("gpu"))
    if key == "hdr" and value == "experimental":
        return experimental_hdr(host, installation, options)
    return disabled_status(installation, key, decisions[key]) if value == "off" else decisions[key]


def disabled_status(installation: Installation, key: str, otherwise: Capability) -> Capability:
    if key in {"wayland", "hdr"}:
        return contracts(installation)[key]
    if key in (*COMPONENTS, "dxvk_hud"):
        return Capability(State.SUPPORTED, "Integration explicitly disabled")
    return otherwise


def resolve(
    host: Host,
    installation: Installation,
    backend: Backend,
    graphics: GraphicsSettings,
    occupied: set[str],
    *,
    dxil: str | None = None,
    disabled_extensions: str = "",
) -> GraphicsPlan:
    options = active_options(graphics)
    if not options:
        return GraphicsPlan()
    check_conflicts(options, occupied, backend)
    if (
        backend == Backend.UMU
        and host.display.gamescope_session
        and options.get("gamemode") == "on"
    ):
        raise ValueError("UMU clears GameMode preload inside Gamescope")
    decisions = report(
        host, installation, backend, options, disabled_extensions=disabled_extensions
    )
    require("backend", decisions["backend"])
    values, warnings = fsr4.contribution(decisions, options, occupied, dxil)
    for key, value in options.items():
        if key == "gpu":
            status, variables = selection(value, host.gpus, host.vulkan)
            require(key, status)
            values.update(variables)
        else:
            require(key, option_status(host, decisions, installation, options, key, value))
            values.update(environment_option(key, value))
    values.update(hud.dxvk_hud(options, installation))
    monitoring = mango.monitoring_selection(
        options,
        host.components.mangohud_version,
        host.monitoring_slots,
        host.umu_monitoring if backend == Backend.UMU else None,
    )
    values.update(monitoring_configuration(host, options, monitoring))
    values.update(translation.environment(options, installation))
    if conflicting := values.keys() & occupied:
        raise ValueError(
            f"Graphics contribution conflicts with environment variable {min(conflicting)}"
        )
    wrappers = wrapper_arguments(host.components, options)
    return GraphicsPlan(
        Environment(tuple(values.items())),
        wrappers,
        monitoring,
        warnings,
    )


def monitoring_configuration(
    host: Host, options: dict[str, str], pci: str | None
) -> dict[str, str]:
    label = (
        gpu_choices.monitoring_label(pci, host.gpus, host.vulkan)
        if pci is not None and options.get("mangohud_gpu_name") == "on"
        else None
    )
    return mangoapp.configuration(options, pci, label)


def require(key: str, capability: Capability) -> None:
    if capability.state != State.SUPPORTED:
        raise ValueError(f"{key}: {capability.reason} ({capability.state.value})")


def environment_option(key: str, value: str) -> dict[str, str]:
    if key in PROTON_OPTIONS:
        return {PROTON_OPTIONS[key]: proton_value(key, value)}
    if key == "shader_cache":
        return {"MESA_SHADER_CACHE_DISABLE": "true" if value == "off" else "false"}
    if key == "vkd3d_cache":
        return {"VKD3D_SHADER_CACHE_PATH": "0"}
    if key == "mangohud":
        return {"MANGOHUD": "1" if value == "on" else "0"}
    return {}


def wrapper_arguments(available: Components, options: dict[str, str]) -> tuple[str, ...]:
    switches = (*gamescope.arguments(options), *mangoapp.arguments(options))
    scope = (available.gamescope, *switches, "--") if options.get("gamescope") == "on" else ()
    gamemode = (available.gamemode,) if options.get("gamemode") == "on" else ()
    return tuple(word for word in (*scope, *gamemode) if word is not None)


def experimental_hdr(host: Host, installation: Installation, options: dict[str, str]) -> Capability:
    contract = contracts(installation)["hdr"]
    if contract.state == State.SUPPORTED and (
        options.get("wayland") != "on"
        or host.display.wayland.state != State.SUPPORTED
        or host.vulkan.hardware.state != State.SUPPORTED
    ):
        return Capability(
            State.UNAVAILABLE,
            "Experimental HDR requires native Wayland and observed hardware Vulkan",
        )
    return contract


def mesa_cache_status(host: Host, pci: str | None) -> Capability:
    devices = selected_devices(host, pci)
    if devices and all(is_mesa_hardware(device) for device in devices):
        return Capability(State.SUPPORTED, "Mesa Vulkan shader-cache setting")
    return Capability(State.UNKNOWN, "No unambiguous Mesa Vulkan target for the shader cache")


def selected_devices(host: Host, pci: str | None) -> tuple[PhysicalDevice, ...]:
    devices = host.vulkan.devices
    if pci is not None:
        gpu = next((item for item in host.gpus if item.pci == pci), None)
        chosen = physical_device(gpu, host.gpus, host.vulkan) if gpu else None
        devices = (chosen,) if chosen else ()
    return devices


def is_mesa_hardware(device: PhysicalDevice) -> bool:
    return device.acceleration == "hardware" and device.driver_id in MESA_DRIVERS


def pipeline_library_status(host: Host, pci: str | None) -> Capability:
    devices = selected_devices(host, pci)
    extension = "VK_EXT_graphics_pipeline_library"
    if not devices or any(device.extensions is None for device in devices):
        return Capability(State.UNKNOWN, "DXVK pipeline-library device extension is unverified")
    if any(extension not in (device.extensions or ()) for device in devices):
        return Capability(State.UNSUPPORTED, "Vulkan device lacks graphics pipeline library")
    return Capability(State.SUPPORTED, "Vulkan graphics pipeline library was observed")
