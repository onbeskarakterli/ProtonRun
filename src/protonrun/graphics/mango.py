"""MangoHud keyboard and PCI telemetry settings verified against its Linux source."""

from protonrun.graphics.hardware import Gpu

SHORTCUT_FIELDS = {
    "mangohud_toggle": ("toggle_hud", "Shift_R+F12"),
    "mangohud_toggle_preset": ("toggle_preset", "Shift_R+F10"),
    "mangohud_toggle_position": ("toggle_hud_position", "Shift_R+F11"),
}
# Other upstream defaults outside the allowed key choices cannot collide.
RESERVED_SHORTCUTS = {"Shift_R+F9": "reset_fps_metrics"}
MONITORING_KEYS = {"mangohud_gpu_mode", "mangohud_gpu", "mangohud_gpu_name"}
MONITORING_DRIVERS = {"amdgpu", "nvidia", "i915", "xe", "panfrost", "panthor", "msm_dpu", "msm_drm"}


def shortcuts(options: dict[str, str]) -> tuple[str, ...]:
    assigned = dict(RESERVED_SHORTCUTS)
    overrides = []
    for key, (action, default) in SHORTCUT_FIELDS.items():
        value = options.get(key, default)
        if value in assigned:
            raise ValueError(
                f"MangoHud shortcut {value} conflicts between {assigned[value]} and {action}"
            )
        assigned[value] = action
        if key in options:
            overrides.append(f"{action}={value}")
    return tuple(overrides)


def monitoring(options: dict[str, str], gpus: tuple[Gpu, ...]) -> tuple[str, ...]:
    mode = options.get("mangohud_gpu_mode")
    if mode not in {"follow", "specific"}:
        # Without a PCI selector or gpu_list upstream returns all available GPUs.
        return ()
    key = "gpu" if mode == "follow" else "mangohud_gpu"
    pci = options.get(key)
    if pci is None:
        raise ValueError(f"MangoHud {mode} monitoring requires an explicit {key} PCI address")
    matches = tuple(gpu for gpu in gpus if gpu.pci == pci)
    if len(matches) != 1:
        raise ValueError(f"MangoHud monitoring GPU {pci} is missing or ambiguous")
    gpu = matches[0]
    if gpu.kernel_driver not in MONITORING_DRIVERS:
        raise ValueError(f"MangoHud monitoring driver for {pci} is unavailable or unverified")
    if not any(node.rsplit("/", 1)[-1].startswith("renderD") for node in gpu.nodes):
        raise ValueError(f"MangoHud monitoring GPU {pci} has no visible DRM render node")
    return (f"pci_dev={pci}",)
