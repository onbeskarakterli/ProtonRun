"""Process-scoped DXVK and VKD3D-Proton compatibility settings."""

from protonrun.core.installations import Installation
from protonrun.graphics.contracts import GE_11


def environment(options: dict[str, str], installation: Installation) -> dict[str, str]:
    values = frame_rate_override(options, installation)
    config = {}
    if "dxvk_fps" in options:
        fps = options["dxvk_fps"]
        config.update({"dxgi.maxFrameRate": fps, "d3d9.maxFrameRate": fps})
    if "dxvk_gpl" in options:
        config["dxvk.enableGraphicsPipelineLibrary"] = (
            "True" if options["dxvk_gpl"] == "on" else "False"
        )
    if config:
        values["DXVK_CONFIG"] = ";".join(f"{key}={value}" for key, value in config.items())
    if "dxvk_log" in options:
        values.update(DXVK_LOG_LEVEL=options["dxvk_log"], DXVK_LOG_PATH="none")
    if "vkd3d_log" in options:
        values["VKD3D_DEBUG"] = options["vkd3d_log"]
    return values


def frame_rate_override(options: dict[str, str], installation: Installation) -> dict[str, str]:
    fps = options.get("vkd3d_fps")
    if fps is None:
        return {}
    dxvk = options.get("dxvk_fps", fps)
    if GE_11.fullmatch(installation.version) and int(dxvk) != int(fps):
        raise ValueError(
            "GE ProtonFixes mirrors VKD3D_FRAME_RATE into DXVK; use one typed translator cap"
        )
    return {"VKD3D_FRAME_RATE": fps}
