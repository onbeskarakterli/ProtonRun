# Upstream technical research

Checked on **2026-12-07**. The baseline uses GE-Proton11-17, UMU 1.4.4,
Valve Proton's `proton_10.0` branch (observed head `e91ca2be0df2cef4c230cbbc0b86604d73a0bbf6`), and OptiScaler v0.9.5. Other sources are
identified by their branch, distribution release, or specification. This is
a source review. Runtime, driver, game, desktop, and package validation remain
required.

## Launch contracts

| Backend | Source findings and limitations |
|---|---|
| UMU 1.4.4 | Invoke `umu-run` with executable and separate arguments. Set an absolute `PROTONPATH` for the selected installation and explicit `WINEPREFIX` for the shared or chosen prefix. `GAMEID` defaults to `umu-default` and `STORE` is optional. UMU prepares a Steam Linux Runtime container without requiring Steam. Its prefix setup may create cache directories, touch `tracked_files`, replace a `pfx` symlink, and create user-directory links. It can use a real nested `pfx` directory or self-link `pfx` for a Wine-style layout. Treat first launch as a potential write. Use `UMU_LOG=1` for verbose launcher logs. [README](https://github.com/Open-Wine-Components/umu-launcher/tree/1.4.4) · [Tagged launch code](https://github.com/Open-Wine-Components/umu-launcher/blob/1.4.4/umu/umu_run.py) |
| Direct Valve Proton 10.0 | The script requires `STEAM_COMPAT_DATA_PATH` and derives the Wine prefix as `pfx` beneath that root. Prefix setup also reads `STEAM_COMPAT_CLIENT_INSTALL_PATH` and checks Steam assets. Validate the selected build's client-path requirements without inventing a Steam installation path for the user. The script dispatches verbs including `run` and `waitforexitandrun`. A direct invocation skips UMU runtime provisioning and container setup. Host libraries, Vulkan, build layout, bundled runtime assumptions, and Steam-dependent games need separate validation. GE availability through UMU does not establish direct compatibility. [Proton script](https://github.com/ValveSoftware/Proton/blob/proton_10.0/proton) · [Branch documentation](https://github.com/ValveSoftware/Proton/tree/proton_10.0) |

Use the [existing installation guide](existing-installations.md) for prefix
adoption. Test clean and existing prefixes, links and concurrent use, paths
with spaces, exit and log propagation, and supported build changes.

## GE-Proton graphics controls

GE-Proton11-17 documents native Wine Wayland through
`PROTON_ENABLE_WAYLAND` or `PROTON_USE_WAYLAND`. The X11 driver is the normal
alternative and can run through XWayland in a Wayland session. HDR can be
detected automatically on supported DX11 and DX12 paths. Older HDR flags
have changed semantics across releases. In this release `PROTON_FORCE_HDR`
overrides native Wayland reporting, while `DXVK_NO_HDR` disables reporting
and takes precedence. Ordinary X11/XWayland may only see SDR. Gamescope
has a separate HDR feedback path. Verify compositor, monitor, display
driver, and Vulkan presentation support. [GE-Proton11-17 README](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/README.md#hdr)

| Capability | Candidate control and applicability |
|---|---|
| WineD3D and synchronization | `PROTON_USE_WINED3D` selects the documented OpenGL-backed path for applicable Direct3D versions. `PROTON_NO_ESYNC` and `PROTON_NO_FSYNC` are documented disable switches. Inspect the selected build and kernel support before exposing a synchronization choice. [GE-Proton11-17 options](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/README.md) |
| Diagnostics | `PROTON_LOG=1` enables a Proton log. Confirm log directory and name for the backend and build. Preserve command exit status and keep environment secrets out of diagnostics. [Valve Proton options](https://github.com/ValveSoftware/Proton/tree/proton_10.0) |
| HUD and FPS limits | DXVK documents `DXVK_HUD` and the `dxgi.maxFrameRate` and `d3d9.maxFrameRate` settings. Apply these only to the API paths they control. MangoHud has a wrapper and per-game configuration including FPS limiting. Verify its visibility across the runtime boundary and avoid stacking limiters. [DXVK README](https://github.com/doitsujin/dxvk) · [DXVK configuration](https://github.com/doitsujin/dxvk/blob/master/dxvk.conf) · [MangoHud](https://github.com/flightlessmango/MangoHud) |
| GameMode | The optional `gamemoderun` wrapper requests host GameMode. Check installation, runtime visibility, and service availability. [GameMode](https://github.com/FeralInteractive/gamemode) |
| Fullscreen FSR | `WINE_FULLSCREEN_FSR` and its strength and custom-mode options are GE's Vulkan fullscreen scaling path. Treat this independently of temporal FSR upgrades. [GE-Proton11-17 options](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/README.md) |

### FSR 4 and model selection

GE uses opt-in `PROTON_FSR4_UPGRADE=1` to acquire `amdxcffx64.dll` for
compatible FSR 3.1 games. The manifest determines the default DLL version.
A version request can fall back if unavailable, so report the actual resolved
DLL or mark the result unknown. GE documents the same switch for RDNA 3
and marks `PROTON_FSR4_RDNA3_UPGRADE` obsolete. It also documents an explicit
DLL path. Keep downloads with the upstream mechanism and verify its integrity
and write behavior for the selected build. [GE-Proton11-17 FSR instructions](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/README.md#enabling-fsr-4) · [Upstream DLL manifest repository](https://github.com/loathingkernel/proton-upscalers)

Default to automatic model selection. GE documents `FSR4_MODEL` and
`PROTON_FSR4_MODEL` with `fp8`, `int8`, `int8_lite`, and `int8_rdna2`.
INT8 is relevant to RDNA 3, subject to DLL, driver, and title support. The tagged README records 4.1.1 as the manifest default on 2026-09-27 and no 4.1.2 entry on 2026-11-29. Those are upstream snapshots, and the live default remains unverified.
`int8_lite` requires DLL 4.1.2 or newer. GE documents
`DXIL_SPIRV_CONFIG=wmma_rdna3_workaround` for FP8 emulation on RDNA 3.
Treat emulation and older-generation overrides as experimental and report
compatibility only for verified combinations. The variable itself accepts
choices without validating GPU suitability. Keep upscaling and frame
generation independent even when an indicator can display both.
[GE-Proton11-17 FSR instructions](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/README.md#enabling-fsr-4)

## OptiScaler

OptiScaler v0.9.5 replaces compatible temporal upscaler inputs such as
DLSS, XeSS, and FSR. It documents Fakenvapi and Nukem's dlssg-to-fsr3 as
bundled since 0.9. Nukem's route requires native DLSS frame generation.
OptiFG can provide experimental DX12 frame generation in games without a
native path. Upstream describes FSR3-FG, FSR4-FG, and XeFG output paths and
game-dependent HUD handling. Actual support depends on game input, graphics
API, GPU, and backend. Keep separate capability flags for upscaler input,
upscaler output, frame generation input, and frame generation output.
[Tagged README](https://github.com/optiscaler/OptiScaler/blob/v0.9.5/README.md)

Use the upstream release and supported injection filename for the selected
title. The Linux instructions use a matching `WINEDLLOVERRIDES` entry,
such as `dxgi=n,b` when the selected installation uses `dxgi.dll`.
Configure through the release's `OptiScaler.ini` schema. Review optional
installer actions, including additional plugin downloads, before presenting
them for authorization. Apply install and update through the shared
ownership and rollback workflow. Preserve existing settings and back up the
previous version before replacement. Remove only tracked artifacts and
restore originals on rollback. Reconcile or report external changes before
touching affected paths. [Manual installation](https://github.com/optiscaler/OptiScaler/wiki/Manual-Installation) · [Automated installation](https://github.com/optiscaler/OptiScaler/wiki/Automated-Installation) · [Tagged configuration](https://github.com/optiscaler/OptiScaler/blob/v0.9.5/Config.md)

Offer one owner for overlapping upscaler or frame-generation hooks by default.
GE's DLL selection and OptiScaler's proxy loading or bundled components can
affect the same call path. The reviewed documentation does not establish a
general stacking contract. Validate load order, module origins, rendering,
frame pacing, and restore behavior before allowing a specific combination.
Avoid separate managers for bundled components. Anti-cheat and unknown title
compatibility must follow the [product safety rules](product-specification.md#safe-game-modifications).

### Capability detection

Use Vulkan physical-device enumeration, properties, and feature and extension
queries. Record vendor and device IDs, driver and Vulkan API version, and
the device used by the game. Map GPU generation through maintained verified
data, and assess both host discovery and the effective runtime device.
Include session, compositor, bitness, game API, and upstream build in the
decision. PCI presence alone is insufficient on multi-GPU and hybrid systems.
Unknown device selection or unverified combinations need an explicit unknown
state. [Vulkan device and queue chapter](https://github.com/KhronosGroup/Vulkan-Docs/blob/main/chapters/devsandqueues.adoc)

## Desktop integration

| Target | Integration to verify |
|---|---|
| Nautilus | Python extension implementing the Nautilus menu-provider API. Check the GTK4-era Nautilus API and package dependency on supported desktops. [Upstream example](https://github.com/GNOME/nautilus-python/blob/master/examples/open-terminal.py) |
| Dolphin | KDE service-menu desktop files with selected MIME filters and action groups. Verify KF5/KF6 paths, permissions, and placeholder handling against installed versions. [KIO source](https://github.com/KDE/kio/blob/master/src/widgets/kfileitemactions.cpp) · [KDE service menu documentation](https://develop.kde.org/docs/apps/dolphin/service-menus/) |
| Thunar | Use the Custom Actions provider. Verify command substitution and installation through the supported configuration interface while preserving existing actions. [Thunar UCA source](https://github.com/xfce-mirror/thunar/blob/master/plugins/thunar-uca/thunar-uca-provider.c) |
| Nemo | Use user-installable `.nemo_action` definitions with MIME/type and selection filters. [Nemo upstream sample](https://github.com/linuxmint/nemo/blob/master/files/usr/share/nemo/actions/sample.nemo_action) |
| Caja | Evaluate python-caja menu provider and versioned API availability. [Python Caja upstream example](https://github.com/mate-desktop/python-caja/blob/master/examples/open-terminal.py) |
| PCManFM-Qt | libfm-qt implements desktop-entry custom actions and scans `file-manager/actions` in XDG data locations. Verify the supported entry fields and behavior against the packaged version. [Menu integration](https://github.com/lxqt/libfm-qt/blob/b85bb6e5368365267e6365d569d150fad8bada93/src/filemenu.cpp) · [Action discovery](https://github.com/lxqt/libfm-qt/blob/b85bb6e5368365267e6365d569d150fad8bada93/src/customactions/fileaction.cpp) |
| COSMIC Files | Evaluate Open With first. Reviewed upstream sources did not establish a supported third-party context-menu API. Track the upstream contract and verify against the target release. [COSMIC Files source](https://github.com/pop-os/cosmic-files) |

For the general fallback register a Freedesktop application entry with the
approved application ID, supported executable MIME types, and an `Exec`
field code such as `%f` for a single local file. Verify real MIME detection
for Windows EXEs on the target systems and validate desktop entries using
the distribution's tooling. Installation may add a handler. Changing user
defaults requires explicit action. Verify argument handling for spaces,
special characters, and multiple selections. The official Freedesktop
documentation hosts returned HTTP 403 through the environment proxy, so
recheck the published specifications before implementing these entries.
[Desktop Entry Specification](https://specifications.freedesktop.org/desktop-entry-spec/latest/) · [MIME Applications Associations](https://specifications.freedesktop.org/mime-apps-spec/latest/) · [Shared MIME Database](https://specifications.freedesktop.org/shared-mime-info-spec/latest/)

## Licensing and redistribution

Valve Proton and GE-Proton supply composite license inventories. Review the
actual shipped files, their license notices, and corresponding-source
requirements per selected release. UMU and OptiScaler publish GPLv3 license
texts. Confirm their precise source grants and release inventories, including
third-party artifacts. The presence of an AMD, NVIDIA, Intel, or bundled mod
DLL in an upstream mechanism does not itself grant ProtonRun permission to
mirror or redistribute it. Use upstream acquisition and user-owned copies
where terms allow. Require a release-specific inventory, rights review,
notices, and any source obligations before bundling binaries. This review
did not inspect binary archives or confirm AMD DLL redistribution rights. The AMD GPUOpen site was blocked by the proxy. The RDNA 3 findings above describe GE-Proton and OptiScaler contracts, with AMD driver and binary terms still to verify.
[Valve license](https://github.com/ValveSoftware/Proton/blob/proton_10.0/LICENSE) · [GE license](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/LICENSE) · [UMU license](https://github.com/Open-Wine-Components/umu-launcher/blob/1.4.4/LICENSE) · [OptiScaler license](https://github.com/optiscaler/OptiScaler/blob/v0.9.5/LICENSE)

See the [technical decisions](technical-decisions.md) for runtime floors,
native packaging evidence, and prerequisites for implementation.
