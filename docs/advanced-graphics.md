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
and delegates to upstream. Disabling MangoHud, Gamescope, or the DXVK HUD
keeps their child settings saved and skips their runtime checks and
contributions. Switching from Custom to a preset keeps the custom indicators
for the next time Custom is selected. Dual-overlay permission applies only
while both typed overlays are enabled. The launch plan lists saved inactive
keys in `inactive_graphics_options`. The catalogue exposes the dependencies
as `active_when`. Stored values still undergo schema 2 validation, and older
`dxvk_hud=fps`, `full`, and `off` values retain their behavior.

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
| `mangohud_order` | Comma-separated row IDs in display priority order. Omitted rows keep their default relative order after the listed rows. Use `auto` to reset. |
| `mangohud_width` | 0–4096 pixels, mapped to `width`. Zero lets MangoHud calculate the width. |
| `mangohud_spacing` | −0.2–1, mapped to `cellpadding_y` as a fraction of the font-dependent spacing unit. The typed default is −0.10. |
| `mangohud_position` | Top, middle or bottom positions from `graphics-options`, mapped to `position`. |
| `mangohud_font_size` | 8–96, mapped to `font_size`. The typed default is 18. ProtonRun sets the secondary font to two-thirds of the main size (12 at the default). |
| `mangohud_opacity` | 0–1, mapped to text and element `alpha`. |
| `mangohud_fps` | 0–1000, mapped to `fps_limit`. Zero disables the limiter. |
| `mangohud_toggle` | Visibility shortcut. Default is Right Shift + F12. |
| `mangohud_toggle_preset` | Preset cycling shortcut. Default is Right Shift + F10. |
| `mangohud_toggle_position` | Position switching shortcut. Default is Right Shift + F11. |
| `mangohud_gpu_mode` | `auto` delegates to MangoHud and preserves its external configuration when no other typed options apply. `follow` monitors the explicitly selected rendering PCI device. `specific` uses `mangohud_gpu`. `all` selects all GPUs detected by MangoHud by leaving the process-scoped PCI and index filters unset. |
| `mangohud_gpu` | Lowercase PCI address such as `0000:03:00.0`. Applies only in Specific mode. |
| `mangohud_gpu_name` | `on` or `off` for GPU name display. Follow and Specific show the monitored GPU on a separate row. Automatic and All keep MangoHud’s native application GPU indicator. |

The default row order is FPS, GPU, VRAM, CPU, RAM, then the frametime graph.
Only selected rows appear. Existing Custom profiles retain their selected
telemetry and use the default order until a separate order is saved. The
`graphics-options` catalogue exposes `default_order` and `row_labels` for
a future drag-and-drop editor. For example,
`--graphics mangohud_order=ram,vram,fps,gpu_stats,cpu_stats,frame_timing`
puts RAM first when RAM is enabled. Width, spacing, font size, and position
can each be overridden independently. The upstream numeric frametime is
part of the FPS row, GPU temperature, clock and power are part of the GPU
row, and CPU temperature is part of the CPU row. Selecting these details
also enables their parent rows so that the measurements are visible.
The secondary size also applies to native GPU names and MangoApp's resolution
indicator. MangoHud uses this same font for other secondary text, including
custom text and driver or engine labels when shown. The main metric font
and configured spacing, width and row order are unchanged.
[MangoHud secondary text rendering](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/hud_elements.cpp)

Typed layouts use MangoHud's ordered renderer and emit each row key once.
They pin the upstream preset to `-1` and point `MANGOHUD_PRESETSFILE` at
`/dev/null` for the child process. This prevents a second set of RAM, VRAM
or other rows from being added by a MangoHud preset. ProtonRun's FPS, Basic,
Performance, and Custom layouts remain selectable per launch or profile.
The MangoHud preset-cycle shortcut has only one layout to cycle through
during a typed launch. A launch with only `mangohud=on` continues to use
MangoHud's own preset file and cycling behavior.
[MangoHud ordered renderer](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/hud_elements.cpp) ·
[MangoHud environment parser](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay_params.cpp)

Shortcuts accept `Shift_R`, `Control_R`, or `Alt_R` with F1–F12. Only
explicit overrides are emitted. Each shortcut can reset independently with
`auto`. ProtonRun checks conflicts against the other effective shortcuts and
the upstream Right Shift + F9 FPS-metrics reset. No shortcuts are handled by
ProtonRun itself.
[MangoHud 0.8.4 defaults and parser](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay_params.cpp)

### MangoApp in Gamescope

Enable `gamescope=on` and `mangohud=on` to select MangoApp automatically.
ProtonRun checks for `mangoapp` on PATH and for `--mangoapp` in the
selected Gamescope executable's help. Gamescope starts its own overlay,
and ProtonRun disables MangoHud injection in the game. A standard launch
continues to use the MangoHud layer.

MangoApp reuses presets, metric selection and ordering, style, and
shortcuts. The shared controls include FPS, numeric frametime, its graph,
and GPU and CPU telemetry. `mangoapp_fsr` and `mangoapp_resolution` are
catalogue switches that default to on for MangoApp and can be set to off
independently. The resolution indicator is MangoApp's display size. It
does not measure an intermediate Gamescope output buffer.

MangoApp rejects a positive `mangohud_fps`, Follow or Specific GPU
monitoring, and the game GPU-name indicator. Use `gamescope_fps` for a
compositor cap. Automatic and All monitoring remain available. Disable the
DXVK HUD and remove external MangoHud environment overrides for typed
MangoApp launches. Cursor capture remains a separate
`gamescope_cursor_grab` control.

The maintainer validated MangoApp with an external Gamescope wrapper and
with a ProtonRun-managed launch on Arch Linux. Portable tests cover wrapper
composition for both backends. [Runtime results](development-graphics.md#protonrun-managed-mangoapp-and-frame-limiting)
[Gamescope 3.17.1 options](https://github.com/ValveSoftware/gamescope/blob/3.17.1/src/main.cpp) ·
[MangoApp configuration and telemetry](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/app/main.cpp)

### Monitoring GPU selection

`hardware` lists each GPU's model, unique display label, PCI identity, device
classification where known, and per-backend monitoring availability with a
reason. Model names come from unambiguous Vulkan evidence or an installed PCI
database when available. Equal model names receive a PCI suffix. Use
`--monitor-gpu "MODEL OR LABEL"` to choose a monitor by name. Profiles and
future selectors store the PCI identity in `mangohud_gpu`. An ambiguous
label must be resolved explicitly.

Follow and Specific pass the canonical PCI identity to MangoHud 0.8.4
for both Direct Proton and UMU. ProtonRun checks for a unique host DRM
match during planning and again before launch. MangoHud applies the filter
inside the runtime, so the selected device can appear at any render-node
index. Missing or ambiguous host identities stop planning. Hot-plug and
container visibility can still affect telemetry after the final check.

MangoHud's environment parser treats unescaped colons as separators.
The canonical profile value `0000:03:00.0` therefore becomes the literal
config field `pci_dev=0000\:03\:00.0`. The child receives these backslashes
directly in its environment. The maintainer confirmed in live UMU logs
that an unescaped value was read as `0000` and emitted unknown-option
errors for the remaining parts. The escaped value selected renderD128
at `0000:03:00.0` with both AMD GPUs present and restored utilization,
temperature, power, and VRAM telemetry without PCI parse errors.
[MangoHud environment parser](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay_params.cpp) ·
[MangoHud PCI selection](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/gpu.h)

Automatic leaves the existing MangoHud configuration in charge when there
are no other typed options. All emits process-scoped configuration without
a GPU filter. Follow uses the explicitly selected rendering PCI identity;
Specific uses its separately selected monitoring identity and leaves the
rendering choice alone. With name display enabled, Follow and Specific
show a short label on a separate row immediately before GPU telemetry.
ProtonRun derives the name from graphics-specific Vulkan or PCI database
evidence. CPU and APU marketing strings are excluded. If an exact model
is unavailable, the label uses a known vendor and GPU class or a PCI
identity. MangoHud starts a new table row for each element in the ordered
vertical HUD, so the label and telemetry values occupy separate rows.
ProtonRun shortens long names for the compact overlay. Very narrow HUD
widths can still clip the name. Automatic and All retain the application
GPU indicator. Use telemetry or runtime debug output to confirm actual
GPU selection.
[MangoHud vertical layout](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay.cpp) ·
[MangoHud custom text renderer](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/hud_elements.cpp)

### Optional UMU inventory diagnostic

`--umu-drm-log PATH` can check a selected identity against a recent
MangoHud debug inventory from the same launch setup. Repeated complete
passes are accepted when identical. Missing or duplicate identities in
the supplied evidence are reported. The runtime inventory may differ
from the host in node names, order, or visible devices. Without a log,
the host check validates the target while MangoHud performs PCI matching
in the runtime. MangoHud 0.8.4 can show no telemetry if the target is
absent there, and picks the first match if duplicate identities exist
only inside the runtime.

The earlier index-based workaround required the host and UMU inventories
to match and rewrote the index at launch. The escaped selector supersedes
that workaround and removes the need for a runtime probe or a per-launch
hook. Runtime verification of every container configuration and MangoHud
release remains separate from the confirmed 0.8.4 result.

Simultaneous typed DXVK and MangoHud overlays require `allow_dual_hud=on`. ProtonRun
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

### VKD3D-Proton frame limiting

Use `--graphics vkd3d_fps=120` to request a process-scoped
`VKD3D_FRAME_RATE=120` override on a reviewed build with either launch
backend. Values are integers from 0 to 1000. Zero disables VKD3D-Proton's
positive environment override. Omit the option or use `auto` to delegate
to upstream. The setting does not change VSync, monitoring, Gamescope, or
system configuration. Other active frame constraints can still affect
the observed rate.

The bundled VKD3D-Proton revisions reviewed for GE-Proton11-17 and
Valve Proton 10.0 document and implement the variable. GE-Proton11-17's
ProtonFixes also mirrors it into DXVK settings. ProtonRun rejects differing
typed translator values on the GE 11 series to avoid ambiguous precedence.
Use at most one positive typed frame limiter. Detectable external limiter
settings also conflict.
[GE bundled VKD3D-Proton](https://github.com/HansKristian-Work/vkd3d-proton/blob/16ff748bd71a8662ac993fdf66f79370357608c4/README.md#frame-rate-limit) ·
[Valve bundled VKD3D-Proton](https://github.com/HansKristian-Work/vkd3d-proton/blob/21a49c975df83a7c5e7c0a68b5c1fb58f23df7c1/README.md#frame-rate-limit) ·
[GE ProtonFixes translation](https://github.com/Open-Wine-Components/umu-protonfixes/blob/fbdf2cf6854cc5dc094f47a30b739f436da1ff7f/utilities.py)

## Gamescope

Gamescope is optional and disabled by default. Enable it with
`gamescope=on`. Gamescope needs a nested display endpoint
and observed hardware Vulkan. When advanced settings are requested, ProtonRun
runs the selected executable's `--help` once and checks each required switch
and each requested scaler or filter value. A successful help probe is valid
with or without a reported version. Missing switches or values limit only
the affected options. A failed probe or an unlisted set of allowed values
leaves the affected capabilities unknown. Help confirms the command-line
interface, so launch behavior still needs runtime validation.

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
Wayland, experimental HDR, or typed rendering GPU selection is blocked.
Monitoring uses MangoApp in this mode. UMU plus Gamescope plus GameMode
remains blocked because UMU clears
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

The launch plan omits sensitive environment values and game arguments. The
maintainer confirmed overlay telemetry, a Gamescope 720p borderless launch,
and 60 FPS with matching nested refresh and cap. The matching values did
not isolate the cap, and subsequent tests found it ineffective in that
configuration. The example uses Gamescope
FSR and an explicit output resolution. The maintainer verified FSR activation
with an external Gamescope wrapper. Intermediate output resolution still needs
independent measurement. [Maintainer’s existing Arch results](development-graphics.md#arch-linux-validation)


### Verify model-name selection on Arch Linux

Run the inventory and use the exact GPU label it prints. If two model names
match, use the displayed label with the PCI suffix. The Direct Proton launch
below keeps its existing rendering policy while selecting MangoHud telemetry
by name. Use the same game and options first with `--plan`, then without it.

```bash
PYTHONPATH="$PWD/src" python -m protonrun.cli hardware
read -r -p 'Absolute GE-Proton11-17 directory: ' proton
read -r -p 'Absolute Windows executable path: ' exe
read -r -p 'Absolute Steam client directory: ' steam
read -r -p 'GPU label from hardware report: ' model
scratch="$(mktemp -d)"

args=(--backend direct --steam-client "$steam" --managed-prefix
      --compat-root "$scratch/telemetry" --proton "$proton"
      --graphics dxvk_hud=off --graphics mangohud=on
      --graphics mangohud_preset=performance --monitor-gpu "$model")

PYTHONPATH="$PWD/src" python -m protonrun.cli launch "${args[@]}" --plan "$exe"
PYTHONPATH="$PWD/src" python -m protonrun.cli launch "${args[@]}" "$exe"
```

For an independent rendering check, add `--graphics gpu=0000:03:00.0`
before the executable and use the integrated GPU's label for monitoring.
Check that the requested adapter's utilization and VRAM are shown. With
name display enabled, the separate label identifies the requested device.

For UMU, use the same model selector without a log.

```bash
umu_args=(--backend umu --managed-prefix --compat-root "$scratch/umu-telemetry"
          --proton "$proton" --graphics dxvk_hud=off --graphics mangohud=on)

PYTHONPATH="$PWD/src" python -m protonrun.cli launch "${umu_args[@]}" \
  --monitor-gpu "$model" --plan "$exe"
PYTHONPATH="$PWD/src" python -m protonrun.cli launch "${umu_args[@]}" \
  --monitor-gpu "$model" "$exe"
```

For troubleshooting, capture a brief unfiltered run by adding
`--graphics mangohud_gpu_mode=all --env MANGOHUD_LOG_LEVEL=debug --raw-log`
before the executable instead of `--monitor-gpu`. Inspect the resulting
private `.raw` file for `GPU Found:` rows. The same log can be supplied
with `--umu-drm-log PATH` in a later plan. Raw logs can contain sensitive
information.

[MangoHud debug level](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay.cpp) ·
[Private raw-log location](development-launch.md)
