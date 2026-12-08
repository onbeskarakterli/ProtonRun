# Development graphics

Run from the repository root with Python 3.11 or later. These commands use the
source checkout and the standard library.

```bash
PYTHONPATH="$PWD/src" python -m protonrun.cli hardware
read -r -p 'Absolute path to the installed GE-Proton11-17 directory: ' proton
read -r -p 'Absolute path to a test Windows executable: ' exe
PYTHONPATH="$PWD/src" python -m protonrun.cli launch --isolated --proton "$proton" --plan "$exe"
```

`hardware` reports host observations. `launch --plan` also reports the effective
graphics settings, selected backend and Proton build, capability reasons,
wrapper order, and environment variable names. It omits environment values
and application arguments. Inspect an explicit override with `--plan --graphics
OPTION=VALUE`. An unsupported or unverified requested option stops planning or
launch with a reason, except that an unavailable native FSR 4 upgrade is skipped
with a diagnostic. Without `--plan`, use a disposable managed prefix for
real testing. `--inspect` remains the separate prefix approval preview.

## Native Proton FSR 4 upgrade

`fsr4_upgrade=on` requests GE-Proton's native upgrade for a compatible
FSR 3.1 title. It defaults to off and can be stored per profile. An explicit
`off` overrides a saved `on`. Both `off` and an unset option preserve
upstream defaults by contributing neither `PROTON_FSR4_UPGRADE` nor
`FSR4_UPGRADE`. This leaves any upstream automatic activation on eligible
GPUs and any components already installed in the prefix in place. The setting
controls ProtonRun's opt-in request only.

GE-Proton11-17 consumes `PROTON_FSR4_UPGRADE=1` and calls its bundled
ProtonFixes upscaler setup before running the game. The value `1` selects the
manifest default `amdxcffx64.dll`, and the runtime chooses the model unless an active typed model override is set.
ProtonRun reads the installed Proton script and ProtonFixes sources to verify
the interface. It neither executes a capability probe nor uses a version
allowlist. The same contribution goes to UMU and Direct Proton through
their normal `waitforexitandrun` paths. GE can acquire DLLs and write to the
compatibility root and Wine prefix on a live launch. ProtonRun does not acquire
the DLL itself or change the game directory for this option.
[GE-Proton11-17 activation guide](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/README.md#enabling-fsr-4) ·
[GE-Proton11-17 launch script](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/proton) ·
[Pinned ProtonFixes implementation](https://github.com/open-wine-components/umu-protonfixes/blob/fbdf2cf6854cc5dc094f47a30b739f436da1ff7f/upscalers.py)

The launch plan separates `fsr4_runtime`, `fsr4_hardware`, and
`fsr4_activation`. Runtime support means the installed interface was
observed. Host GPU discovery cannot prove the actual runtime GPU, driver,
default model, or title compatibility. A software-only Vulkan inventory
makes the upgrade unavailable. If the runtime is supported and hardware
compatibility is unknown, an explicit request lets upstream try the upgrade.
An unavailable or unverified runtime skips the request with a diagnostic.
An explicit request combined with an external upgrade, model, upscaler
disable, or relevant override is rejected by variable name. Remove the
external setting or turn off the typed option. In-game activation remains
unknown until a live test confirms it.

Use a disposable prefix and an executable with known FSR 3.1 support.
Inspect the plan first. To test Direct Proton, replace `--backend umu`
with `--backend direct --steam-client "$steam"` and use a separate fresh
compatibility root.

```bash
scratch="$(mktemp -d)"
PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend umu \
  --managed-prefix --compat-root "$scratch/umu" --proton "$proton" \
  --plan --graphics fsr4_upgrade=on "$exe"
PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend umu \
  --managed-prefix --compat-root "$scratch/umu" --proton "$proton" \
  --graphics fsr4_upgrade=on --env FSR_WATERMARK=1 "$exe"
```

Enable FSR upscaling in the game and look for an FSR 4 indication in the
upscaling watermark during gameplay. A plan, a downloaded DLL, or a ProtonFixes
setup message alone cannot establish activation. OptiScaler and Frame Generation remain outside the native upgrade integration.

## Native FSR 4 model and indicator

`fsr4_model` and `fsr4_indicator` persist per profile and apply only with
`fsr4_upgrade=on`. The default model is `auto`, which leaves selection to
the runtime. The indicator defaults to off. Turning it on uses
`PROTON_FSR4_INDICATOR=1` when the installed Proton script exposes the
watermark switch. GE's switch enables both upscaling and frame-generation
watermarks. It does not turn on frame generation.

GE-Proton11-17's Wine accepts `FSR4_MODEL` and falls back to
`PROTON_FSR4_MODEL` when the first is absent or empty. The override is
applied only to AMD devices. ProtonRun sets the canonical `FSR4_MODEL`
after inspecting the installed Wine module for the interface. It also
checks installed Wine and VKD3D for the RDNA 3 emulation interface before
setting the workaround. These read-only binary checks establish interface
evidence for the reviewed x86_64 layout. They cannot prove that a game
loads those modules or uses the requested model.
[GE model selection patch](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/patches/proton/fsr4-model-select.patch) ·
[GE INT8 and FP8 reporting patch](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/patches/proton/fsr4-model-int8-without-emulated-fp8.patch) ·
[Pinned dxil-spirv configuration](https://github.com/HansKristian-Work/dxil-spirv/blob/7ce4a2d2aae92fd4a078c10a59178bafa0668af0/dxil_converter.cpp)

| Model | Compatibility decision |
| --- | --- |
| `auto` | No model override. Native FSR 4 retains upstream selection. |
| `fp8` | Host-native FP8 evidence comes from Vulkan FP8 cooperative matrices. RDNA 3 can request emulation with the installed interfaces and observed RADV FP16 cooperative matrices. RDNA 2 without native FP8 cannot use this path. |
| `int8` | Requests the native integer model. The reviewed provider prefers native FP8 when it is reported, including the normal RDNA 4 FP8 path, so ProtonRun rejects the incompatible INT8 request when it observes native FP8. The check accounts for explicit VKD3D extension masks. |
| `int8_lite` | Requests the INT8 Lite model and requires an FSR DLL version of at least 4.1.2. |
| `int8_rdna2` | Requests the RDNA 2 integer model. The driver and game must still support it. |

GPU evidence comes from host PCI/sysfs architecture and Vulkan driver and
feature observations. Select the rendering GPU by PCI when several GPUs
are exposed. ProtonRun leaves an ambiguous or unrecognized GPU combination
unknown and avoids guessing an emulation path. Observed FP8 or emulation
capabilities do not prove that the selected device or feature is available
inside UMU or used by the title. Explicit overrides are rejected for
observed non-AMD rendering GPUs since the reviewed Wine path ignores them.

Only an active `int8_lite` request with a recognized interface checks
the upstream manifest, using a bounded HTTPS metadata read. ProtonRun
uses the last stable entry, matching ProtonFixes' default policy, and
rejects an observed default older than 4.1.2 or a manifest with no stable
DLL. Unreachable or unrecognized metadata leaves the requirement unknown
and the request produces a warning. The manifest can change before Proton
launches, and the loaded DLL version remains unverified. Capability
inspection downloads no DLL and writes no cache.
[ProtonFixes manifest resolver](https://github.com/open-wine-components/umu-protonfixes/blob/fbdf2cf6854cc5dc094f47a30b739f436da1ff7f/upscalers.py) ·
[Upstream manifest](https://loathingkernel.github.io/proton-upscalers/manifest.json)

The plan separates the requested model, Wine model interface,
`fsr4_model_hardware`, `fsr4_model_emulation`, `fsr4_model_dll`, and
`fsr4_activation`. An unrecognized model interface or unverified required
emulation skips the model override with a warning. The native upgrade
request can still proceed. External model or watermark settings that
conflict with typed settings are reported by name. Unrelated
`DXIL_SPIRV_CONFIG` values are preserved. When FP8 emulation is selected,
the reviewed runtime needs the exact value `wmma_rdna3_workaround`.
An identical external value is reused. A different value produces a
conflict because adding a token would break the runtime's exact match.

For an RDNA 3 live comparison, set `pci` to the rendering GPU's PCI
address from `protonrun hardware` and reuse the `proton` and `exe` variables
from above. Run once per model with fresh compatibility data. Add
`--plan` before `"$exe"` to inspect the environment before a live launch.
For Direct Proton, use `--backend direct --steam-client "$steam"` and a fresh
scratch directory.

```bash
scratch="$(mktemp -d)"
for model in int8 fp8; do
  PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend umu \
    --managed-prefix --compat-root "$scratch/$model" --proton "$proton" \
    --graphics "gpu=$pci" --graphics fsr4_upgrade=on \
    --graphics "fsr4_model=$model" --graphics fsr4_indicator=on "$exe"
done
```

Enable FSR in the game and record the watermark and any runtime evidence
that distinguishes the actual loaded model. A visible FSR 4 watermark
alone confirms the upscaler in that session, but may not identify its model.

## Evidence and limits

GPU discovery reads PCI class, IDs and bound driver from Linux sysfs and
reports visible DRM character device nodes. It visits all display-class PCI
devices. Architecture labels derived from AMD GC IP versions are inferences.
Other IDs and architectures can remain unknown. An integrated or discrete
label comes from an unambiguous match to a Vulkan device. The first GPU in
the report carries no special meaning. [Linux 6.18 AMD GPU IP discovery](https://github.com/torvalds/linux/blob/v6.18/drivers/gpu/drm/amd/amdgpu/amdgpu_discovery.c)

When installed, `vulkaninfo` probes the host loader and enumerates available
devices, upstream-reported driver versions and API versions, instance extensions
and layers. The Vulkan report separates enumeration from hardware acceleration.
CPU devices such as Lavapipe stay in the inventory as software. Integrated
and discrete Vulkan GPUs count as hardware, and other device types remain
unverified. Software-only Vulkan leaves hardware features such as experimental
HDR and Gamescope unavailable. PCI GPU matching uses hardware Vulkan devices.
Inspection also requests per-device extensions and verifies the device
identity before attaching the result. Missing tools, failed probes, and
unmatched details leave the corresponding capabilities unknown. The probe
describes the host and does not guarantee visibility within a Steam Linux
Runtime container. Vulkan RT, HDR and game performance are outside what an
extension list alone can certify. [Vulkan-Tools SDK 1.4.328.1 summary and device reporting](https://github.com/KhronosGroup/Vulkan-Tools/blob/vulkan-sdk-1.4.328.1/vulkaninfo/vulkaninfo.cpp)

A Wayland socket is evidence of an available endpoint. XDG session and
display variables are hints. `DISPLAY` during Wayland suggests an X server
but does not establish that it is XWayland. Session type, Vulkan extensions,
and GPU model do not establish compositor, monitor, or end-to-end HDR support.
HDR remains unknown in the capability report, including when experimental
activation is requested.

- **Supported** means the required evidence for the option or launch mechanism
  was observed within the report's stated scope.
- **Unsupported** means an observed contract or combination is incompatible.
- **Unavailable** means a required component or endpoint could not be found.
- **Unknown** means there was insufficient evidence to establish compatibility.

## Settings and upstream contracts

See [advanced graphics options](advanced-graphics.md) for custom HUDs,
translator diagnostics, Gamescope arguments, and the graphics option catalogue.

Use a `graphics` object in global defaults or application launch options.
Set a temporary override with repeatable `--graphics OPTION=VALUE` flags.
Precedence is per key from factory defaults to global settings, saved profile,
and finally the launch override. All options accept `auto`, which restores
upstream behavior for that key. Conflicting inherited or user-supplied
variables stop an explicit typed choice rather than silently overriding it.

| Option | Explicit values and behavior |
|---|---|
| `gpu` | Lowercase PCI address such as `0000:03:00.0`. Mesa RADV and Intel use `DRI_PRIME=pci-0000_03_00_0!`. NVIDIA proprietary PRIME offload requires a single NVIDIA GPU and the observed Optimus Vulkan layer. Ambiguous PCI-to-Vulkan matches are rejected. |
| `wayland` | `on` or `off` using verified GE `PROTON_ENABLE_WAYLAND`. Enabling needs an observed Wayland socket. |
| `hdr` | `experimental` or `off` using GE `PROTON_ENABLE_HDR`. Experimental activation needs explicit native Wayland and observed hardware Vulkan. Display compatibility remains unverified. |
| `dxvk_hud` | Off by default. Also supports `fps`, `basic`, `performance`, `full`, and `custom` via `DXVK_HUD`. |
| `dxvk_fps` | Integer 0–1000 using the verified DXGI and D3D9 frame-rate configuration keys. Zero leaves limit selection to upstream behavior. |
| `vkd3d_fps` | Integer 0–1000, passed to VKD3D-Proton as `VKD3D_FRAME_RATE`. Zero disables the positive override. `auto` leaves the environment unchanged. |
| `vkd3d_cache` | `off` disables the internal VKD3D-Proton cache with `VKD3D_SHADER_CACHE_PATH=0`. |
| `wined3d` | `on` or `off` using `PROTON_USE_WINED3D`. The fallback conflicts with an enabled DXVK HUD, DXVK frame cap, or experimental HDR. |
| `esync`, `fsync`, `ntsync` | `off` uses each verified Proton disable switch. Automatic mode leaves synchronization to the selected build. The host report records whether `/dev/ntsync` is visible. |
| `shader_cache` | `on` or `off` for the Mesa disk shader cache, via `MESA_SHADER_CACHE_DISABLE`. Requires a verified Mesa target or unambiguous all-Mesa Vulkan inventory. |
| `mangohud` | `on` or `off`. Standard launches use a host MangoHud executable and Vulkan layer. Gamescope launches use the host MangoApp executable and advertised `--mangoapp` support. |
| `gamemode`, `gamescope` | `on` or `off`. Enable requires an installed wrapper. Nested Gamescope also needs a Wayland socket or an indicated X11 endpoint, plus observed hardware Vulkan. |

Graphics contracts were reviewed against GE-Proton11-17 and Valve Proton 10.0.
Compatible numbered releases in those series can use the same controls when
the installed Proton script has the expected environment handler and
compatibility flag. An absent key in a reviewed series is unsupported. A
different handler or an unreviewed series remains unknown. Bundled DXVK and
VKD3D controls use the reviewed series contract plus the script's WineD3D
handler as evidence. This does not inspect the bundled DLL contents.
Valve exposes WineD3D, Esync and Fsync controls under this policy. GE also
exposes Wayland, HDR and the NTSync disable switch. Wine 11 enables NTSync
when available.
[GE-Proton11-17 script](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/proton) · [Valve Proton 10.0 script](https://github.com/ValveSoftware/Proton/blob/e91ca2be0df2cef4c230cbbc0b86604d73a0bbf6/proton) · [Wine 11.0 announcement](https://github.com/wine-mirror/wine/blob/wine-11.0/ANNOUNCE.md)

The GPU and cache mechanisms were checked against Mesa 25.3 documentation.
NVIDIA uses `__NV_PRIME_RENDER_OFFLOAD=1`, `__GLX_VENDOR_LIBRARY_NAME=nvidia`
and `__VK_LAYER_NV_optimus=NVIDIA_only`, as documented for PRIME offload and
shown in upstream GameMode's hybrid GPU example. NVIDIA's hosted guide
returned HTTP 403 during verification, so the offload command was checked
against the GameMode source example and requires the observed Optimus layer. DXVK and VKD3D settings apply
to the respective translators and may have no effect when a game uses
another API. [Mesa environment variables](https://docs.mesa3d.org/envvars.html) · [NVIDIA PRIME offload](https://download.nvidia.com/XFree86/Linux-x86_64/570.133.07/README/primerenderoffload.html) · [DXVK 3.2 branch bundled by GE](https://github.com/doitsujin/dxvk/blob/ac01fcec0d7d0ecd526694bcf6bbe1dd51f4e7b6/README.md) · [Valve-bundled DXVK configuration parser](https://github.com/doitsujin/dxvk/blob/3cb664e1260926e2ade95aa7eca6d9ff8c742106/src/util/config/config.cpp) · [VKD3D-Proton 3.2](https://github.com/HansKristian-Work/vkd3d-proton/tree/v3.2)

## Optional integrations

ProtonRun passes structured arguments in the order `gamescope --`,
`gamemoderun`, backend executable, then backend and game arguments. MangoHud
uses the Vulkan environment switch. Detection recognizes the legacy overlay
layer and upstream CPU-family names such as `VK_LAYER_MANGOHUD_overlay_x86`
and `VK_LAYER_MANGOHUD_overlay_x86_64`. A detected layer confirms host
availability. The maintainer confirmed overlay visibility in the UMU session
described under [Arch Linux validation](#arch-linux-validation).
[MangoHud 0.8.4 layer manifest](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/mangohud.json.in)

Gamescope combined with typed GPU
selection or native Wayland is blocked pending a verified contract. The
Gamescope overlay uses [MangoApp](advanced-graphics.md#mangoapp-in-gamescope).
With UMU 1.4.4, Gamescope plus GameMode is rejected because UMU deliberately
clears `LD_PRELOAD` in a Gamescope session. Detection checks host tools and
best-effort version output. Daemon access, container visibility and actual
overlay or compositor operation still require a real launch.
[MangoHud 0.8.1](https://github.com/flightlessmango/MangoHud/tree/v0.8.1) · [GameMode 1.8.2](https://github.com/FeralInteractive/gamemode/tree/1.8.2) · [Gamescope 3.16.15](https://github.com/ValveSoftware/gamescope/tree/3.16.15) · [UMU 1.4.4](https://github.com/Open-Wine-Components/umu-launcher/blob/1.4.4/umu/umu_run.py)

To exercise a known GE setting after inspecting the plan, use a managed test
prefix. These commands deliberately use separate directories for each backend.

```bash
scratch="$(mktemp -d)"
PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend umu \
  --managed-prefix --compat-root "$scratch/umu" --proton "$proton" \
  --graphics dxvk_hud=fps "$exe"
read -r -p 'Absolute path to the Steam client directory: ' steam
PYTHONPATH="$PWD/src" python -m protonrun.cli launch --backend direct --steam-client "$steam" \
  --managed-prefix --compat-root "$scratch/direct" --proton "$proton" \
  --graphics dxvk_hud=fps "$exe"
```

The optional host-tool contracts were checked on 2026-12-07. Automated Phase 4
validation uses synthetic PCI, Vulkan and display evidence and controlled
processes. The maintainer's real Arch Linux results are recorded below.
[Phase 3 real runtime results](development-launch.md#validation-status)


## Arch Linux validation

The maintainer observed both GPUs in sysfs and matched both to RADV Vulkan
devices. The Radeon RX 7900 XT (RDNA 3) was at `0000:03:00.0`. The Ryzen 7
7800X3D integrated GPU (RDNA 2) was at `0000:18:00.0`. The Vulkan loader
and both devices reported API version 1.4.363. Both devices reported RADV driver version 26.3.1. ProtonRun detected a GNOME
Wayland socket. MangoHud 0.8.4 was installed. The NTSync kernel module was
available but unloaded. GameMode and Gamescope were absent during that initial run.

UMU launched successfully with the RX 7900 XT explicitly selected. The
full DXVK HUD was visible and the DXVK 60 FPS limit took effect. Launches
with native Wayland enabled and disabled succeeded, and normal shutdown
returned exit code 0. With native Wayland enabled, the game initially
opened at 1024×768. Changing its resolution in the game settings resolved
that issue. After the MangoHud layer-detection correction, a MangoHud-enabled
UMU launch completed with exit code 0, and the maintainer visually confirmed
that the MangoHud overlay displayed correctly during the game session.

A Direct Proton launch using a new temporary managed prefix also accepted
explicit RX 7900 XT selection. The FPS-only DXVK HUD was visible, the 60 FPS
limit took effect, and the game showed fresh settings as expected for the new
prefix. The game closed normally.

The successful launches confirm the tested configuration behavior. The
actual rendering GPU and native Wayland protocol usage were not
independently confirmed. End-to-end HDR remains unverified.


### Final graphics observations

The maintainer ran a custom DXVK HUD with FPS, frametimes, and GPU utilization.
The frametime graph appeared separately in the lower-left corner and the game
launched normally. Scale and opacity were configured. Their exact visual
values were not measured independently.

A process-scoped MangoHud overlay appeared in the top-right and eventually
displayed both GPUs. VRAM initially read 0.0 GB, and both memory values
appeared later. Independent sysfs readings were approximately 5.0 GiB for
the RX 7900 XT and 16 MiB for the integrated GPU. Assigning Right Shift + F10
to visibility conflicted with the existing preset shortcut. Removing the
override restored normal visibility toggling.

One preset transition showed overlapping text and missing numerical values.
Position switching sometimes took two or three presses. The causes of those
observations are still undetermined. The later tests below cover the
compact typed layout and Gamescope. Physical rendering GPU selection and
native Wayland protocol usage were not independently instrumented.


### MangoHud GPU filtering observations

On Arch Linux with MangoHud 0.8.4, the maintainer confirmed that UMU debug
logs consistently enumerated the RX 7900 XT (`renderD128`, `0000:03:00.0`)
before the Ryzen 7800X3D iGPU (`renderD129`, `0000:18:00.0`). Selecting
`gpu_list=0` showed RX 7900 XT telemetry, selecting `gpu_list=1` showed
iGPU telemetry, and unfiltered monitoring showed both. A custom overlay
displayed CPU, GPU, VRAM, RAM, temperature, power, FPS, and frametime.
The earlier `pci_dev=0000:03:00.0` test lost utilization, temperature,
and VRAM. MangoHud uses an exact string match for PCI filtering, but the
later live test traced the telemetry loss to unescaped colons in the
environment value. Escaping both colons restored telemetry and selected
renderD128 by PCI identity.
[PCI and index filters](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/gpu.h)

Portable tests cover escaped PCI serialization and both backend environments.
The maintainer later confirmed UMU iGPU selection by model name using the recorded inventory. [Verification commands and runtime limitations](advanced-graphics.md#verify-model-name-selection-on-arch-linux)


### Compact MangoHud layout validation

The maintainer validated the compact typed MangoHud layout on Arch Linux.
FPS appeared first, followed by GPU telemetry, VRAM, CPU, RAM, and the
frametime graph. RAM and VRAM appeared once each. This confirms the layout
behavior observed on that setup. [UMU diagnostic path and limits](advanced-graphics.md#optional-umu-inventory-diagnostic)


### Arch Linux compatibility follow-up

| Area | Maintainer-confirmed result |
|---|---|
| Direct Proton | MangoHud monitored the RX 7900 XT. GE-Proton11-17 launched successfully with a digitless compatibility root after the ProtonFixes correction. |
| UMU | MangoHud monitored the Ryzen iGPU selected by PCI identity with the recorded inventory diagnostic. Rendering and monitoring selection worked independently. |
| MangoHud layout | Custom ordering and the compact layout worked. The overlay displayed the selected rows without duplication. |
| Native Wayland and HDR | The Witcher 3 DX12 detected and activated HDR under native Wayland on GNOME. The display's end-to-end HDR output was not independently measured. |
| GNOME scaling | At 125% scaling, the game saw 3072×1728 under XWayland and the full 3840×2160 under native Wayland on the tested display. |
| Gamescope 3.17.1 | The game launched with 1280×720 internal resolution and borderless mode. It showed 60 FPS with both nested refresh and cap set to 60. That observation did not isolate the effect of the limiter. |

### Gamescope and MangoApp follow-up

With Gamescope 3.17.1 externally wrapped around ProtonRun, the maintainer
tested The Witcher 3 DX12 on an RX 7900 XT under GNOME Wayland at 125%
scaling. Native 4K ran at 28–29 FPS. Gamescope scaling from 1440p to 4K
ran at approximately 41 FPS. MangoApp showed FSR activation and confirmed
ON/OFF switching. FSR improved perceived detail, with no observed FPS
difference from Linear at the same internal resolution. The Gamescope
virtual display reported 2560×1440, and GNOME captured a 3840×2160
screenshot. The intermediate Gamescope output buffer was not independently
measured. `--force-grab-cursor` corrected relative mouse input.

The maintainer also confirmed UMU iGPU selection by model name with the
previous recorded-inventory diagnostic. HDR activation is confirmed, and
end-to-end HDR output remains unmeasured.
[Current PCI selection and diagnostics](advanced-graphics.md#optional-umu-inventory-diagnostic)

### ProtonRun-managed MangoApp and frame limiting

On Arch Linux with GNOME Wayland, an RX 7900 XT, GE-Proton11-17 and
Gamescope 3.17.1, the maintainer launched The Witcher 3 DX12 using
ProtonRun-managed MangoApp. Process inspection confirmed the expected
Gamescope arguments and the MangoApp child process. Nested refresh was
144 Hz, and the in-game frame cap was Unlimited throughout.

| Gamescope cap | `VKD3D_FRAME_RATE` | VSync | Main-menu FPS |
|---|---|---|---:|
| 144 | Unset | Off | Approximately 3800 |
| 144 | Unset | On | 144 |
| 72 | Unset | On | 144 |
| Disabled | 120 | On | Approximately 95 |
| Disabled | 120 | Off | 120 |

Coil whine stopped when VSync reduced the unrestricted frame rate to 144
FPS. The Gamescope cap was ineffective in this tested configuration.
The earlier 60 Hz and 60 FPS run could not distinguish refresh
synchronization from frame limiting. The 120 FPS run with VSync off
confirmed the raw VKD3D environment override on this setup. These results
do not establish behavior on other Gamescope versions or environments.


### MangoHud monitored device labels

In the maintainer's live test, the RX 7900 XT rendered the game while
MangoHud correctly selected renderD129 for integrated GPU telemetry.
Native `gpu_name` still displayed the RX 7900 XT. Setting `gpu_name=0`
and `gpu_text=AMD iGPU` displayed the intended telemetry label. ProtonRun
now derives the label from the selected PCI identity for either backend.


The maintainer later observed a Ryzen CPU marketing name in the integrated
GPU's Vulkan properties and long labels overlapping values in the compact
HUD. ProtonRun now filters CPU/APU marketing names, falls back to PCI
graphics evidence or a generic GPU label, and uses a separate text row.
Live layout verification of the revised label is pending.
