from pathlib import Path

import pytest

from protonrun.core.executables import Executable
from protonrun.core.graphics import GraphicsSettings
from protonrun.core.settings import ApplicationSettings, LaunchOptions, LaunchRequest, Profile
from protonrun.graphics.activation import active_options
from protonrun.graphics.catalog import catalog
from protonrun.graphics.hud import mango_config
from protonrun.storage.profiles import Profiles

# MangoHud 0.8.4 dispatches these renderer keys in token order, using the
# final boolean value even when an earlier occurrence of the same key was off.
ROW_KEYS = {"fps", "gpu_stats", "vram", "cpu_stats", "ram", "frame_timing"}
DEFAULT_ORDER = ["fps", "gpu_stats", "vram", "cpu_stats", "ram", "frame_timing"]
ALL_ITEMS = "ram,gpu_power,cpu_temp,frame_timing,vram,gpu_temp,fps,gpu_core_clock,frametime"


def config(**options: str) -> dict[str, str]:
    return mango_config(options, "0000:03:00.0")


def config_pairs(values: str) -> list[tuple[str, str]]:
    return [(key, value) for key, value in (token.split("=", 1) for token in values.split(","))]


def rendered_rows(tokens: list[tuple[str, str]]) -> list[str]:
    effective = dict(tokens)
    return [key for key, _ in tokens if key in ROW_KEYS and effective[key] == "1"]


def test_typed_layout_orders_all_rows_and_preserves_telemetry() -> None:
    env = config(mangohud_preset="custom", mangohud_items=ALL_ITEMS)
    pairs = config_pairs(env["MANGOHUD_CONFIG"])
    assert rendered_rows(pairs) == DEFAULT_ORDER
    values = dict(pairs)
    assert len(pairs) == len(values)
    assert all(values[key] == "1" for key in ALL_ITEMS.split(","))
    assert values["legacy_layout"] == "0" and values["preset"] == "-1"
    assert values["pci_dev"] == r"0000\:03\:00.0"
    assert values["font_size"] == "18" and values["font_size_secondary"] == "12"
    assert values["cellpadding_y"] == "-0.10"
    assert env["MANGOHUD_PRESETSFILE"] == "/dev/null"


def test_reorder_ignores_disabled_rows_and_keeps_style_independent() -> None:
    values = config(
        mangohud_preset="custom",
        mangohud_items="vram,ram,fps",
        mangohud_order="frame_timing,ram,cpu_stats,fps",
        mangohud_font_size="22",
        mangohud_width="240",
        mangohud_spacing="0.15",
        mangohud_position="bottom-right",
    )["MANGOHUD_CONFIG"]
    pairs = config_pairs(values)
    assert rendered_rows(pairs) == ["ram", "fps", "vram"]
    fields = dict(pairs)
    assert fields["font_size_secondary"] == "14.67"
    assert [fields[key] for key in ("font_size", "width", "cellpadding_y", "position")] == [
        "22",
        "240",
        "0.15",
        "bottom-right",
    ]


def test_profile_preserves_order_and_catalog_exposes_rows(tmp_path: Path) -> None:
    exe = Executable.identify(tmp_path / "example.exe")
    profiles = Profiles(tmp_path / "profiles.json")
    order = "ram,cpu_stats,fps"
    options = LaunchOptions(graphics=GraphicsSettings((("mangohud_order", order),)))
    profiles.save(Profile(exe, options))
    effective = LaunchRequest(exe).effective(ApplicationSettings(), profiles.load(exe))
    assert dict(effective.graphics.entries)["mangohud_order"] == order
    assert "mangohud_order" not in active_options(effective.graphics)

    setting = catalog()["mangohud_order"]
    assert setting["control"] == "order"
    assert setting["default_order"] == tuple(DEFAULT_ORDER)
    assert setting["active_when"] == {"mangohud": ("on",)}


@pytest.mark.parametrize("order", ["fps,fps", "gpu_temp,fps", "", "ram,"])
def test_invalid_layout_order_is_rejected(order: str) -> None:
    with pytest.raises(ValueError, match="mangohud_order"):
        GraphicsSettings((("mangohud_order", order),))


@pytest.mark.parametrize("visibility", ["off", "auto"])
def test_hidden_or_inherited_gpu_label_is_unchanged(visibility: str) -> None:
    preferences = {"mangohud_preset": "basic"}
    if visibility == "off":
        preferences["mangohud_gpu_name"] = visibility
    values = dict(config_pairs(config(**preferences)["MANGOHUD_CONFIG"]))
    assert "gpu_text" not in values
    assert values.get("gpu_name") == ("0" if visibility == "off" else None)
