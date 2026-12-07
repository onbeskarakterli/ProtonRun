# Advanced graphics options

Use `PYTHONPATH="$PWD/src" python -m protonrun.cli graphics-options` to list
stable setting IDs, control types, accepted values, ranges, defaults,
dependencies, conflicts and upstream references. The catalogue groups controls
under Display and Window, Performance, Monitoring and HUD, Synchronization,
Graphics Compatibility, and Advanced and Diagnostics. It is independent of
GTK. See [development graphics](development-graphics.md) for live availability
and the launch-plan command.

Set values in the existing `graphics` object or with repeatable
`--graphics ID=VALUE` flags. Global defaults, profile overrides, and
launch overrides combine per key. Explicit `auto` clears an inherited setting
and delegates to upstream. To reset a custom HUD, reset the preset and its
custom items or styling independently. Settings use the existing schema 2,
and older `dxvk_hud=fps`, `full`, and `off` values retain their behavior.

## DXVK HUD

The factory preset is Off. With no ProtonRun override, DXVK can still use
the user's existing environment or config file. Explicit `dxvk_hud=off`
passes `DXVK_HUD=0`.

| Preset | Indicators |
|---|---|
| `off` | None |
| `fps` | FPS only |
| `basic` | FPS, device and driver information, GPU utilization |
| `performance` | FPS, frame times, GPU utilization, memory usage |
| `full` | Every indicator the bundled DXVK includes |
| `custom` | A comma-separated `dxvk_hud_items` list |

Common indicators in the reviewed builds are `fps`, `frametimes`, `devinfo`,
`gpuload`, `memory`, `drawcalls`, `submissions`, `pipelines`,
`compiler`, `descriptors`, `version`, `allocations`, and `cs` (command
stream statistics). `latency` is confirmed for the DXVK bundled with
GE-Proton11-17 only. The reviewed HUDs have no separate sampler,
D3D feature-level, or graphics pipeline library indicators. The device
indicator displays the driver name and version; pipeline counts are
separate from pipeline library availability.
[GE-bundled HUD items](https://github.com/doitsujin/dxvk/blob/ac01fcec0d7d0ecd526694bcf6bbe1dd51f4e7b6/src/dxvk/hud/dxvk_hud.cpp) ·
[Valve-bundled HUD items](https://github.com/doitsujin/dxvk/blob/3cb664e1260926e2ade95aa7eca6d9ff8c742106/src/dxvk/hud/dxvk_hud.cpp)

An enabled preset accepts `dxvk_hud_scale` from 0.25 to 4 and
`dxvk_hud_opacity` from 0.1 to 1. Both default to DXVK's value of 1.
The style and indicator list share a single `DXVK_HUD` contribution.
[DXVK HUD parsing](https://github.com/doitsujin/dxvk/blob/ac01fcec0d7d0ecd526694bcf6bbe1dd51f4e7b6/src/dxvk/hud/dxvk_hud_item.cpp)

## MangoHud

Plain `mangohud=on` continues to use the user's existing configuration.
Adding typed options selects a process-scoped `MANGOHUD_CONFIG` for the
child and requires a recognized 0.8-series host version and a detected
Vulkan overlay layer. ProtonRun creates no MangoHud configuration files.
It rejects typed customization when conflicting external config variables
are present. Host evidence does not establish UMU container visibility.

| Setting | Accepted values |
|---|---|
| `mangohud_preset` | `fps`, `basic` (FPS, CPU and GPU load), `performance` (FPS, frame time, GPU load, VRAM and graph), or `custom`. Other typed settings without a preset use Basic. |
| `mangohud_items` | With Custom, a comma-separated selection of `fps`, `frametime`, `cpu_stats`, `cpu_temp`, `gpu_stats`, `gpu_temp`, `gpu_core_clock`, `gpu_power`, `vram`, `ram`, and `frame_timing`. |
| `mangohud_position` | Top, middle or bottom positions from `graphics-options`, mapped to `position`. |
| `mangohud_font_size` | 8–96, mapped to `font_size`. |
| `mangohud_opacity` | 0–1, mapped to text and element `alpha`. |
| `mangohud_fps` | 0–1000, mapped to `fps_limit`. Zero disables the limiter. |
| `mangohud_toggle` | `Shift_R`, `Control_R`, or `Alt_R` plus F1–F12, such as `Shift_R+F10`. |

Telemetry requires suitable hardware, drivers and permissions. Simultaneous
typed DXVK and MangoHud overlays require `allow_dual_hud=on`. ProtonRun
rejects multiple positive typed FPS limiters and detectable external
environment conflicts. A game or implicit driver config file can still
enforce its own cap. [MangoHud 0.8.4 sample config](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/data/MangoHud.conf) ·
[Environment configuration parser](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay_params.cpp)

## Proton and translator options

- `nvapi=off` uses `PROTON_DISABLE_NVAPI=1` only with the verified Proton
  handler. Automatic mode follows the selected Proton build.
  [GE-Proton11-17](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/proton) ·
  [Valve Proton 10.0](https://github.com/ValveSoftware/Proton/blob/e91ca2be0df2cef4c230cbbc0b86604d73a0bbf6/proton)
- `dxvk_gpl=on|off` sets `dxvk.enableGraphicsPipelineLibrary` and merges its
  setting with the DXGI and D3D9 frame cap in one `DXVK_CONFIG`. Enabling
  requires the Vulkan device extension to be observed. DXVK still decides
  whether it can use the feature. `auto` retains DXVK's defaults.
  [DXVK configuration](https://github.com/doitsujin/dxvk/blob/ac01fcec0d7d0ecd526694bcf6bbe1dd51f4e7b6/dxvk.conf)
- `dxvk_log` accepts `none,error,warn,info,debug` and suppresses DXVK log files
  with `DXVK_LOG_PATH=none`. `vkd3d_log` accepts
  `none,err,info,fixme,warn,trace`. External log file overrides conflict with
  these typed controls. ProtonRun's existing `--raw-log` option captures
  subprocess output for inspection.
  [DXVK debugging](https://github.com/doitsujin/dxvk/blob/ac01fcec0d7d0ecd526694bcf6bbe1dd51f4e7b6/README.md) ·
  [VKD3D-Proton 3.2 diagnostics](https://github.com/HansKristian-Work/vkd3d-proton/blob/v3.2/README.md)

GPU selection, Mesa and VKD3D shader-cache controls, and synchronization
disable switches remain available through the existing settings.
[Baseline controls](development-graphics.md#settings-and-upstream-contracts)

| Reviewed candidate | Reason deferred or excluded |
|---|---|
| Vendor reporting | Forcing PCI IDs or hiding vendors would change application-visible identity. Independent GPU spoofing is outside this phase. |
| AMD Anti-Lag and NVIDIA Reflex | The researched paths depend on the title, driver, runtime, and extensions. GE's `DXVK_NVAPI_VKREFLEX` also adds an implicit layer and requires NVIDIA and working NVAPI. A general toggle would overstate support. |
| Proton logging | Upstream `PROTON_LOG` writes named files to a log directory which defaults to the home directory. This phase provides translator diagnostics using the existing controlled capture. |
| Wine virtual desktop and its resolution | A Proton session contract independent of an external prefix or registry change has not been verified. Gamescope offers per-process window and resolution options. |
| DXVK Async | No verified switch in the reviewed bundled builds. Graphics pipeline library is a separate mechanism. |
| Additional Vulkan device filters | DXVK and VKD3D filters have different scopes and can remove all enumerated devices. The existing typed PCI selector keeps one coherent policy. |
| Media Foundation options | GE's `PROTON_MEDIACONV_NO_VIDEO` changes the blank media substitution for specific cases. It is not a general Media Foundation compatibility mode. |
| FSR upgrades, OptiScaler, game frame generation | Reserved for Phase 5. |

## Gamescope

Enable with `gamescope=on`. Advanced switches require a detected 3.16-series
host version, a nested display endpoint and observed hardware Vulkan.

| Setting | Mapping |
|---|---|
| `gamescope_internal`, `gamescope_output` | `WIDTHxHEIGHT`, each dimension 200–16384. Internal is the game's virtual render resolution; output controls the Gamescope window. |
| `gamescope_refresh` | Nested display refresh in Hz, 1–1000. |
| `gamescope_fps` | Frame limiter 0–1000. Zero disables it. Gamescope may round the effective limit to a divisor of the refresh rate. |
| `gamescope_window` | `windowed`, `fullscreen`, or `borderless`. A single choice prevents conflicting window flags. |
| `gamescope_scaler` | `integer`, `fit`, `fill`, or `stretch`. |
| `gamescope_filter` | `linear`, `nearest`, `pixel`, `fsr`, or `nis`. The latter two are spatial scaling filters. Integer scaling combined with FSR or NIS is rejected. |
| `gamescope_cursor_delay`, `gamescope_cursor_grab` | Hide delay 0–60000 ms and explicit `on` for forced relative cursor grab. |

Both backends receive Gamescope as an outer command with structured arguments
before `--` and preserve game argument boundaries. Gamescope with native
Wayland, experimental HDR, typed GPU selection, or regular MangoHud is
blocked. UMU plus Gamescope plus GameMode remains blocked because UMU clears
the GameMode preload. Direct Proton can retain GameMode as an inner wrapper.
The Gamescope FSR filter is compositor scaling; it does not configure
in-game FSR or replace game files.
[Gamescope 3.16.15 options](https://github.com/ValveSoftware/gamescope/blob/3.16.15/src/main.cpp) ·
[UMU 1.4.4 preload handling](https://github.com/Open-Wine-Components/umu-launcher/blob/1.4.4/umu/umu_run.py)

## Arch Linux validation commands

Run from the checkout. The sample commands use distinct disposable managed
prefixes. Use a game with the renderer you intend to verify.

```bash
PYTHONPATH="$PWD/src" python -m protonrun.cli hardware
PYTHONPATH="$PWD/src" python -m protonrun.cli graphics-options
read -r -p 'Absolute GE-Proton11-17 directory: ' proton
read -r -p 'Absolute Windows executable path: ' exe
read -r -p 'Absolute Steam client directory: ' steam
scratch="$(mktemp -d)"

PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend umu \
  --managed-prefix --compat-root "$scratch/umu" --proton "$proton" --plan \
  --graphics dxvk_hud=custom --graphics dxvk_hud_items=fps,frametimes,gpuload \
  --graphics dxvk_hud_scale=1.25 --graphics dxvk_fps=60 "$exe"

PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend umu \
  --managed-prefix --compat-root "$scratch/umu" --proton "$proton" \
  --graphics dxvk_hud=custom --graphics dxvk_hud_items=fps,frametimes,gpuload \
  --graphics dxvk_hud_scale=1.25 --graphics dxvk_fps=60 "$exe"

PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend direct \
  --steam-client "$steam" --managed-prefix --compat-root "$scratch/direct" \
  --proton "$proton" --graphics dxvk_hud=off --graphics mangohud=on \
  --graphics mangohud_preset=performance --graphics mangohud_fps=60 "$exe"

PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend direct \
  --steam-client "$steam" --managed-prefix --compat-root "$scratch/gamescope" \
  --proton "$proton" --graphics gamescope=on --graphics gamescope_internal=1280x720 \
  --graphics gamescope_output=1920x1080 --graphics gamescope_window=borderless \
  --graphics gamescope_scaler=fit --graphics gamescope_filter=fsr "$exe"
```

The launch plan omits sensitive environment values and game arguments. Actual
Phase 4B overlay telemetry, frame limiting and scaling still need validation
on the target system. [Maintainer’s existing Arch results](development-graphics.md#arch-linux-validation)
