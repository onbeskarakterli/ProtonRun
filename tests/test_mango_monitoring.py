import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from protonrun.cli import main
from protonrun.cli.graphics import hardware_report, refresh_monitoring
from protonrun.core.commands import Command
from protonrun.core.graphics import Capability, GraphicsSettings, State
from protonrun.core.settings import Backend
from protonrun.graphics import gpu_choices, mango, mango_inventory
from protonrun.graphics.components import Components
from protonrun.graphics.display import Display
from protonrun.graphics.hardware import Gpu
from protonrun.graphics.resolver import Host, resolve
from protonrun.graphics.vulkan import parse_summary
from protonrun.proton.discovery import validate_installation

AMD = "0000:03:00.0"
IGPU = "0000:18:00.0"
NVIDIA = "0000:01:00.0"


def node(root: Path, name: str, pci: str, driver: str, subsystem: str = "pci") -> None:
    device = root / "devices" / pci
    device.mkdir(parents=True, exist_ok=True)
    drivers = root / "drivers"
    (drivers / driver).mkdir(parents=True, exist_ok=True)
    buses = root / "buses" / subsystem
    buses.mkdir(parents=True, exist_ok=True)
    entry = root / "drm" / name
    entry.mkdir(parents=True)
    (entry / "device").symlink_to(device)
    if not (device / "driver").is_symlink():
        (device / "driver").symlink_to(drivers / driver)
        (device / "subsystem").symlink_to(buses)


def test_drm_sequence_matches_upstream_order_and_driver_filter(tmp_path: Path) -> None:
    node(tmp_path, "renderD130", AMD, "amdgpu")
    node(tmp_path, "renderD129", IGPU, "amdgpu")
    node(tmp_path, "renderD105", NVIDIA, "nvidia")
    node(tmp_path, "renderD104", "0000:09:00.0", "nouveau")
    node(tmp_path, "renderD1000", "soc-device", "panthor", subsystem="platform")
    node(tmp_path, "card0", AMD, "amdgpu")
    node(tmp_path, "renderD103", "0000:08:00.0", "amdgpu")
    (tmp_path / "devices/0000:08:00.0/driver").unlink()
    assert mango_inventory.inventory(tmp_path / "drm") == (None, NVIDIA, IGPU, AMD)


def test_unreadable_drm_slot_invalidates_indices(tmp_path: Path) -> None:
    node(tmp_path, "renderD130", AMD, "amdgpu")
    node(tmp_path, "renderD128", IGPU, "amdgpu")
    (tmp_path / "devices" / IGPU / "subsystem").unlink()
    assert mango_inventory.inventory(tmp_path / "drm") is None


@pytest.fixture
def host() -> Host:
    gpus = (
        Gpu(AMD, "0x1002", "0x744c", "AMD", "amdgpu", (), "RDNA 3"),
        Gpu(IGPU, "0x1002", "0x164e", "AMD", "amdgpu", (), "RDNA 2"),
    )
    output = """Vulkan Instance Version: 1.4.363
VK_LAYER_MANGOHUD_overlay_x86_64 (MangoHud)
GPU0:
  vendorID = 0x1002
  deviceID = 0x164e
  deviceName = AMD Radeon Graphics
  deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
  driverID = DRIVER_ID_MESA_RADV
GPU1:
  vendorID = 0x1002
  deviceID = 0x744c
  deviceName = AMD Radeon RX 7900 XT
  deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
  driverID = DRIVER_ID_MESA_RADV
"""
    unknown = Capability(State.UNKNOWN, "fixture")
    return Host(
        gpus,
        parse_summary(output),
        Display("unknown", unknown, unknown, unknown),
        Components(mangohud="/tools/mangohud", mangohud_version="0.8.4"),
        monitoring_slots=(AMD, IGPU),
    )


def test_identical_model_names_offer_distinct_labels_without_guessing(host: Host) -> None:
    original = host.vulkan.devices[1]
    peers = (host.gpus[0], replace(host.gpus[0], pci=NVIDIA))
    choices = gpu_choices.choices(peers, replace(host.vulkan, devices=(original, original)))
    assert choices[0].model == choices[1].model == "AMD Radeon RX 7900 XT"
    assert choices[0].classification == choices[1].classification == "discrete"
    with pytest.raises(ValueError, match="ambiguous"):
        gpu_choices.identity(choices[0].model, choices)
    assert gpu_choices.identity(choices[1].label, choices) == NVIDIA


def test_pci_name_database_is_optional(tmp_path: Path) -> None:
    pci = tmp_path / "pci.ids"
    pci.write_text("1002  AMD\n\t744c  Navi 31 [Radeon RX 7900 XT]\n\t\t1028 0000  OEM\n")
    assert gpu_choices.pci_models(pci, {("0x1002", "0x744c")}) == {
        ("0x1002", "0x744c"): "Navi 31 [Radeon RX 7900 XT]",
    }


def typed(mode: str = "specific") -> GraphicsSettings:
    return GraphicsSettings(
        (
            ("mangohud", "on"),
            ("mangohud_gpu_mode", mode),
            ("mangohud_gpu", AMD),
        )
    )


def test_changed_inventory_recomputes_index_before_spawn(
    host: Host,
    ge_proton_11_17: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installation = validate_installation(ge_proton_11_17)
    contribution = resolve(host, installation, Backend.DIRECT, typed(), set())
    environment = dict(contribution.environment.entries)
    command = Command(("proton",), tmp_path, environment)
    assert "gpu_list=0" in environment["MANGOHUD_CONFIG"]
    monkeypatch.setattr(mango_inventory, "inventory", lambda: (IGPU, AMD))
    refreshed = refresh_monitoring(command, contribution)
    assert "gpu_list=1" in refreshed.environment["MANGOHUD_CONFIG"]
    assert "gpu_list=0" in command.environment["MANGOHUD_CONFIG"]
    monkeypatch.setattr(mango_inventory, "inventory", lambda: (IGPU,))
    with pytest.raises(ValueError, match="changed.*absent"):
        refresh_monitoring(command, contribution)


def test_umu_runtime_inventory_is_not_inferred_from_host(host: Host, ge_proton_11_17: Path) -> None:
    installation = validate_installation(ge_proton_11_17)
    with pytest.raises(ValueError, match="UMU container DRM order has not been verified"):
        resolve(host, installation, Backend.UMU, typed(), set())
    for mode in ("auto", "all"):
        result = resolve(host, installation, Backend.UMU, typed(mode), set())
        assert not any(
            "gpu_list" in value or "pci_dev" in value for _, value in result.environment.entries
        )
    metadata = hardware_report(host)["gpus"]
    assert isinstance(metadata, list)
    assert metadata[0]["monitoring"]["direct"]["state"] == "supported"
    assert metadata[0]["monitoring"]["umu"]["state"] == "unknown"


@pytest.fixture
def named_direct_command(
    host: Host,
    ge_proton_11_17: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> list[str]:
    game = tmp_path / "game.exe"
    game.touch()
    (tmp_path / "steam.sh").touch()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("MANGOHUD_CONFIG", raising=False)
    monkeypatch.delenv("MANGOHUD", raising=False)
    monkeypatch.setattr("protonrun.cli.graphics.observe", lambda *_args, **_kwargs: host)
    return [
        "protonrun",
        "launch",
        "--isolated",
        "--backend",
        "direct",
        "--steam-client",
        str(tmp_path),
        "--proton",
        str(ge_proton_11_17),
        "--graphics",
        "mangohud=on",
        "--monitor-gpu",
        "AMD Radeon RX 7900 XT",
        str(game),
    ]


def test_named_direct_plan_is_read_only(
    named_direct_command: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    command = [*named_direct_command[:-1], "--plan", named_direct_command[-1]]
    monkeypatch.setattr(sys, "argv", command)
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["graphics"]["mangohud_gpu"] == AMD
    assert plan["graphics_environment_names"] == ["MANGOHUD", "MANGOHUD_CONFIG"]
    assert "gpu_list" not in plan
    assert not (tmp_path / "state").exists()
    assert not (tmp_path / "data").exists()


def test_named_launch_passes_recovered_index_to_backend(
    named_direct_command: list[str],
    tmp_path: Path,
    ge_proton_11_17: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = ge_proton_11_17 / "proton"
    script.write_text(
        script.read_text()
        + "import os, sys\n"
        + "from pathlib import Path\n"
        + 'Path(sys.argv[2] + ".monitor").write_text(os.environ["MANGOHUD_CONFIG"])\n'
    )
    monkeypatch.setattr(mango_inventory, "inventory", lambda: (IGPU, AMD))
    monkeypatch.setattr(sys, "argv", named_direct_command)
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 0
    config = (tmp_path / "game.exe.monitor").read_text()
    assert "gpu_list=1" in config and "pci_dev" not in config


def gpu_row(node_name: str, pci: str, driver: str = "amdgpu") -> str:
    return (
        "[2026-12-08 16:00:00.001] [debug] [gpu.cpp:84] GPU Found: "
        f"node_name: {node_name}, driver: {driver}, vendor_id: 1002 device_id: 744c pci_dev: {pci}\n"
    )


ARCH_GPU_ROWS = gpu_row("renderD128", AMD) + gpu_row("renderD129", IGPU)


@pytest.fixture
def umu_drm_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    log = tmp_path / "session.raw"
    log.write_text("unrelated private text\n" + ARCH_GPU_ROWS * 2)
    monkeypatch.setattr(
        mango_inventory, "render_inventory", lambda: (("renderD128", AMD), ("renderD129", IGPU))
    )
    return log


@pytest.mark.parametrize(
    ("runtime_rows", "reason"),
    [
        (gpu_row("renderD128", AMD), "differs from"),
        (gpu_row("renderD129", IGPU) + gpu_row("renderD128", AMD), "differs from"),
        (gpu_row("renderD130", AMD) + gpu_row("renderD129", IGPU), "differs from"),
        (gpu_row("renderD128", NVIDIA, "nvidia") + gpu_row("renderD129", IGPU), "differs from"),
        (gpu_row("renderD128", AMD) * 2, "differs from"),
        (ARCH_GPU_ROWS + gpu_row("renderD128", AMD), "incomplete"),
        (ARCH_GPU_ROWS + gpu_row("renderD129", IGPU) + gpu_row("renderD128", AMD), "conflicting"),
        (
            ARCH_GPU_ROWS + gpu_row("renderD128", NVIDIA) + gpu_row("renderD129", IGPU),
            "conflicting",
        ),
        (ARCH_GPU_ROWS + gpu_row("renderD128", AMD, "nouveau"), "Unsupported MangoHud driver"),
        (gpu_row("renderD128", "invalid"), "Malformed PCI"),
        ("GPU Found: node_name: renderD128", "Malformed MangoHud GPU row"),
        ("unrelated output", "No MangoHud GPU rows"),
        (" " * mango_inventory.MAX_LOG_BYTES, "may be truncated"),
    ],
    ids=[
        "hidden",
        "reordered",
        "renumbered",
        "other-vendor",
        "repeated-hidden",
        "incomplete-pass",
        "reordered-pass",
        "changed-pci",
        "unsupported-driver",
        "pci",
        "partial",
        "none",
        "cap",
    ],
)
def test_umu_runtime_evidence_refuses_invalid_or_different_inventory(
    umu_drm_log: Path, runtime_rows: str, reason: str
) -> None:
    umu_drm_log.write_text(runtime_rows)
    with pytest.raises(ValueError, match=reason):
        mango_inventory.verify_umu_log(umu_drm_log)


def test_umu_follow_and_refresh(
    host: Host,
    ge_proton_11_17: Path,
    umu_drm_log: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entries = mango_inventory.verify_umu_log(umu_drm_log)
    observed = replace(host, umu_monitoring=entries)
    options = typed("follow").override(GraphicsSettings((("gpu", IGPU),)))
    install = validate_installation(ge_proton_11_17)
    contribution = resolve(observed, install, Backend.UMU, options, set())
    environment = dict(contribution.environment.entries)
    assert environment["DRI_PRIME"] == "pci-0000_18_00_0!"
    assert "gpu_list=1" in environment["MANGOHUD_CONFIG"]
    command = Command(("umu-run",), umu_drm_log.parent, environment)
    assert refresh_monitoring(command, contribution) == command
    monkeypatch.setattr(mango_inventory, "render_inventory", lambda: entries[::-1])
    with pytest.raises(ValueError, match="changed before launch"):
        refresh_monitoring(command, contribution)


@pytest.fixture
def umu_command(
    named_direct_command: list[str], umu_drm_log: Path, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    launcher = umu_drm_log.parent / "umu-run"
    launcher.write_text(
        '#!/bin/sh\nprintf "%s\\n%s\\n" "$MANGOHUD_CONFIG" "$DRI_PRIME" > "$1.monitor"\n'
    )
    launcher.chmod(0o700)
    monkeypatch.setenv("PATH", str(launcher.parent))
    return [
        *named_direct_command[:4],
        "umu",
        *named_direct_command[7:-1],
        "--umu-drm-log",
        str(umu_drm_log),
        "--graphics",
        f"gpu={IGPU}",
        named_direct_command[-1],
    ]


def test_umu_plan_reports_runtime_evidence_without_writes(
    umu_command: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", [*umu_command[:-1], "--plan", umu_command[-1]])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 0
    output = capsys.readouterr().out
    plan = json.loads(output)
    assert plan["graphics"]["mangohud_gpu"] == AMD and plan["selected_gpu"] == IGPU
    assert plan["host"]["gpus"][0]["monitoring"]["umu"]["state"] == "supported"
    assert "unrelated private text" not in output and "gpu_list" not in output
    assert not (tmp_path / "state").exists() and not (tmp_path / "data").exists()
    assert not (tmp_path / "game.exe.monitor").exists()


@pytest.mark.parametrize(
    ("model", "index"), [("AMD Radeon RX 7900 XT", 0), ("AMD Radeon Graphics", 1)]
)
def test_umu_launch_passes_mapped_index_to_backend(
    umu_command: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
    index: int,
) -> None:
    umu_command[umu_command.index("--monitor-gpu") + 1] = model
    monkeypatch.setattr(sys, "argv", umu_command)
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 0
    config, rendering = (tmp_path / "game.exe.monitor").read_text().splitlines()
    assert f"gpu_list={index}" in config and "pci_dev" not in config
    assert rendering == "pci-0000_18_00_0!"


def test_umu_mixed_inventory_accounts_for_non_pci_and_ambiguous_slots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "mixed.raw"
    log.write_text(
        gpu_row("renderD128", "", "panthor")
        + gpu_row("renderD129", NVIDIA, "nvidia")
        + gpu_row("renderD130", AMD)
        + gpu_row("renderD131", AMD)
    )
    entries = (
        ("renderD128", None),
        ("renderD129", NVIDIA),
        ("renderD130", AMD),
        ("renderD131", AMD),
    )
    monkeypatch.setattr(mango_inventory, "render_inventory", lambda: entries)
    verified = mango_inventory.verify_umu_log(log)
    status, index = mango.monitoring_status(NVIDIA, Backend.UMU, "0.8.4", None, verified)
    assert status.state == State.SUPPORTED and index == 1
    status, index = mango.monitoring_status(AMD, Backend.UMU, "0.8.4", None, verified)
    assert status.state == State.UNKNOWN and index is None and "ambiguous" in status.reason
    status, index = mango.monitoring_status(NVIDIA, Backend.UMU, "0.8.5", None, verified)
    assert status.state == State.UNKNOWN and index is None and "0.8.4" in status.reason
