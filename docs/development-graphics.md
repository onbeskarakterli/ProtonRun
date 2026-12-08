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
launch with a reason. Without `--plan`, use a disposable managed prefix for
real testing. `--inspect` remains the separate prefix approval preview.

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
| `vkd3d_cache` | `off` disables the internal VKD3D-Proton cache with `VKD3D_SHADER_CACHE_PATH=0`. |
| `wined3d` | `on` or `off` using `PROTON_USE_WINED3D`. The fallback conflicts with an enabled DXVK HUD, DXVK frame cap, or experimental HDR. |
| `esync`, `fsync`, `ntsync` | `off` uses each verified Proton disable switch. Automatic mode leaves synchronization to the selected build. The host report records whether `/dev/ntsync` is visible. |
| `shader_cache` | `on` or `off` for the Mesa disk shader cache, via `MESA_SHADER_CACHE_DISABLE`. Requires a verified Mesa target or unambiguous all-Mesa Vulkan inventory. |
| `mangohud` | `on` or `off` via `MANGOHUD`. Enable requires a host executable and observed Vulkan layer. |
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
selection, native Wayland or MangoHud is blocked pending a verified contract.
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
available but unloaded, and GameMode and Gamescope were absent.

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
observations are still undetermined. Gamescope was absent on the test system,
so its real-game behavior remains unverified. Physical rendering GPU
selection, native Wayland protocol usage, and end-to-end HDR remain
independently unverified.


### MangoHud GPU filtering observations

On Arch Linux with MangoHud 0.8.4, the maintainer confirmed that UMU debug
logs consistently enumerated the RX 7900 XT (`renderD128`, `0000:03:00.0`)
before the Ryzen 7800X3D iGPU (`renderD129`, `0000:18:00.0`). Selecting
`gpu_list=0` showed RX 7900 XT telemetry, selecting `gpu_list=1` showed
iGPU telemetry, and unfiltered monitoring showed both. A custom overlay
displayed CPU, GPU, VRAM, RAM, temperature, power, FPS, and frametime.
The earlier `pci_dev=0000:03:00.0` test lost utilization, temperature,
and VRAM. MangoHud uses an exact string match for PCI filtering, but the
cause of the observed telemetry loss remains unknown.
[PCI and index filters](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/gpu.h)

Portable tests cover the PCI-to-index mapping and the UMU command environment.
Real-game validation of ProtonRun's model-name selection with the recorded
log remains pending. [Verification commands and runtime limitations](advanced-graphics.md#verify-model-name-selection-on-arch-linux)


### Compact MangoHud layout validation

The maintainer validated the compact typed MangoHud layout on Arch Linux.
FPS appeared first, followed by GPU telemetry, VRAM, CPU, RAM, and the
frametime graph. RAM and VRAM appeared once each. This confirms the layout
behavior observed on that setup. Automatic UMU monitoring GPU resolution
remains open. [UMU diagnostic path and limits](advanced-graphics.md#umu-mapping-with-a-recorded-runtime-inventory)


### Arch Linux compatibility follow-up

The maintainer confirmed Direct Proton monitoring of the RX 7900 XT with
a numeric compatibility root, UMU monitoring of the iGPU by PCI identity,
independent rendering and monitoring selection, and custom MangoHud row
ordering. The Witcher 3 DX12 activated HDR with native Wayland on GNOME.
End-to-end HDR output has not been independently measured.

The installed Gamescope 3.17.1 advertised all implemented advanced switches
in its help output. Gamescope runtime validation remains pending. Automatic
UMU monitoring GPU resolution remains an open release requirement.
