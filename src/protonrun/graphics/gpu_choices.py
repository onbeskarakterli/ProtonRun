"""Human-readable GPU choices without order-based PCI association."""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from protonrun.graphics.hardware import Gpu
from protonrun.graphics.selection import matches
from protonrun.graphics.vulkan import PhysicalDevice, Vulkan

CPU_MARKETING = re.compile(
    r"\b(?:ryzen|athlon|epyc|threadripper|core|xeon|pentium|celeron|processor|apu)\b",
    re.IGNORECASE,
)
GRAPHICS_BRAND = re.compile(
    r"\b(?:radeon|geforce|quadro|titan|tesla|rtx|gtx|arc|iris|uhd|hd graphics)\b",
    re.IGNORECASE,
)
GENERIC_MODELS = {"radeon", "radeon graphics", "geforce", "arc", "iris", "uhd graphics"}


@dataclass(frozen=True)
class GpuChoice:
    pci: str
    model: str
    classification: str | None
    label: str


def description(
    gpu: Gpu,
    peers: tuple[Gpu, ...],
    vulkan: Vulkan,
    models: Mapping[tuple[str, str], str],
    *,
    fallback: str,
) -> tuple[str, str | None]:
    candidates = physical_candidates(gpu, vulkan)
    count = sum(
        (peer.vendor_id, peer.device_id) == (gpu.vendor_id, gpu.device_id) for peer in peers
    )
    fallback = models.get((gpu.vendor_id or "", gpu.device_id or "")) or fallback
    if len(candidates) != count:
        return fallback, None
    model = consensus({device.name for device in candidates})
    kind = consensus({device.kind for device in candidates})
    classification = {
        "PHYSICAL_DEVICE_TYPE_DISCRETE_GPU": "discrete",
        "PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU": "integrated",
    }
    return model or fallback, classification.get(kind or "")


def physical_candidates(gpu: Gpu, vulkan: Vulkan) -> tuple[PhysicalDevice, ...]:
    return tuple(
        device
        for device in vulkan.devices
        if device.acceleration == "hardware" and matches(gpu, device)
    )


def fallback_label(gpu: Gpu) -> str:
    return f"{gpu.vendor or 'GPU'} ({gpu.vendor_id or '?'}:{gpu.device_id or '?'})"


def consensus(values: set[str | None]) -> str | None:
    return next(iter(values)) if len(values) == 1 else None


def pci_models(path: Path, devices: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            return parse_models(stream, devices)
    except OSError:
        return {}


def parse_models(lines: Iterable[str], devices: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
    models = {}
    vendor = ""
    for line in lines:
        if line.startswith("\t\t") or not line.strip() or line.startswith("#"):
            continue
        code, _, name = line.strip().partition(" ")
        if not line.startswith("\t"):
            vendor = "0x" + code
            continue
        identity = (vendor, "0x" + code)
        if identity in devices and name.strip():
            models[identity] = name.strip()
    return models


def installed_pci_models(gpus: tuple[Gpu, ...]) -> dict[tuple[str, str], str]:
    devices = {(gpu.vendor_id or "", gpu.device_id or "") for gpu in gpus}
    for path in (
        Path("/usr/share/hwdata/pci.ids"),
        Path("/usr/share/misc/pci.ids"),
        Path("/usr/share/pci.ids"),
    ):
        if models := pci_models(path, devices):
            return models
    return {}


def choices(gpus: tuple[Gpu, ...], vulkan: Vulkan) -> tuple[GpuChoice, ...]:
    models = installed_pci_models(gpus)
    descriptions = [
        (gpu.pci, *description(gpu, gpus, vulkan, models, fallback=fallback_label(gpu)))
        for gpu in gpus
    ]
    counts = Counter(model for _, model, _ in descriptions)
    return tuple(
        GpuChoice(pci, model, classification, f"{model} ({pci})" if counts[model] > 1 else model)
        for pci, model, classification in descriptions
    )


def identity(label: str, available: tuple[GpuChoice, ...]) -> str:
    matches = tuple(choice for choice in available if label in {choice.label, choice.model})
    if not matches:
        raise ValueError(f"Unknown GPU model or label: {label!r}; see the hardware report")
    if len(matches) != 1:
        labels = ", ".join(choice.label for choice in matches)
        raise ValueError(f"GPU model {label!r} is ambiguous; use one of these labels: {labels}")
    return matches[0].pci


def monitoring_label(pci: str, gpus: tuple[Gpu, ...], vulkan: Vulkan) -> str:
    fallback = f"PCI {pci.replace(':', '-')}"
    targets = tuple(gpu for gpu in gpus if gpu.pci == pci)
    if len(targets) != 1:
        return fallback
    target = targets[0]
    model, kind = description(target, gpus, vulkan, {}, fallback="")
    if name := graphics_model(model):
        return name
    identity = (target.vendor_id or "", target.device_id or "")
    if name := graphics_model(installed_pci_models((target,)).get(identity, "")):
        return name
    if kind is None:
        return fallback
    kind_label = {"integrated": "iGPU", "discrete": "dGPU"}[kind]
    return f"{target.vendor} {kind_label}" if target.vendor else kind_label


def graphics_model(name: str) -> str | None:
    cleaned = re.sub(r"(?i)\((?:radv|anv|nvidia|mesa)\b[^)]*\)|\(r\)|\(tm\)", "", name)
    cleaned = " ".join(cleaned.split())
    if CPU_MARKETING.search(cleaned):
        return None
    brand = GRAPHICS_BRAND.search(cleaned)
    if brand is None:
        return None
    model = cleaned[brand.start() :].rstrip(" ]")
    return model if model.casefold() not in GENERIC_MODELS else None
