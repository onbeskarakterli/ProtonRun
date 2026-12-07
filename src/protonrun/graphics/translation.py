"""Process-scoped DXVK and VKD3D-Proton compatibility settings."""


def environment(options: dict[str, str]) -> dict[str, str]:
    values: dict[str, str] = {}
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
