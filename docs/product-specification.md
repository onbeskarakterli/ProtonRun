# Product specification

ProtonRun is a lightweight native Linux launcher for Windows executables running through Proton. This document defines the authoritative scope of v0.1.0. Every listed feature is required for the initial release. Changes to release scope require maintainer approval. The repository is in the foundation phase, and the capabilities described here are planned.

The native GUI uses GTK4, Libadwaita, and PyGObject. The Python core and CLI run independently of GUI libraries. The application follows XDG and Freedesktop standards, targets Wayland and X11 and AMD, NVIDIA, and Intel GPUs, and runs without GNOME, Steam, Heroic, or Lutris as requirements.

ProtonRun focuses on launching executables and configuring compatibility and graphics. Its scope excludes stores, accounts, artwork downloads, telemetry, and unnecessary background services. It reuses upstream tools and existing installations where practical.

### Launching

- Select and launch Windows EXE files.
- Native graphical launcher.
- Command-line interface.
- Bash completion.
- Application menu integration.
- File manager context menu integration.
- Open With support.
- Configurable launch arguments.
- Configurable working directory.
- Custom environment variables.
- Launch logs and diagnostics.
- UMU and direct Proton backends.
- Preserve existing command-line workflows, including scripts already using the `protonrun` name. See [existing installation compatibility](existing-installations.md).

### Profiles

- Remember the last settings for each executable.
- Identify executables using normalized absolute paths.
- Restore saved settings automatically.
- Provide reset-to-default functionality.
- Provide recent applications without creating a game library.
- Handle missing executables and removed Proton versions gracefully.
- Use versioned, validated configuration storage.
- Use atomic configuration writes.

### Prefix management

- A shared prefix is the default.
- Optional custom and isolated prefixes.
- No automatic creation of unnecessary per-game prefixes.
- Preserve existing user data and saves.
- Prevent conflicting concurrent prefix operations.
- Validate compatibility when switching Proton versions.
- Distinguish UMU WINEPREFIX semantics from direct Proton STEAM_COMPAT_DATA_PATH semantics.
- Support existing shared and custom prefixes. Discovery and migration previews leave existing data untouched. Obtain explicit authorization for persistent changes, including upstream upgrades on first launch into an adopted prefix.

### Proton management

- Discover and reuse existing Proton installations, including those under `$XDG_DATA_HOME/proton` (default `~/.local/share/proton`).
- Support configurable search directories.
- Select a default Proton version.
- Allow per-application version selection.
- Download and install supported Proton releases.
- Check for updates.
- Allow optional updates and rollback.
- Preserve pinned versions.
- Prevent removal of active or required components.
- Reuse existing installations whenever possible.

### Graphics and performance

Research and verify available options against official upstream documentation and the installed Proton version.

Support applicable options for:

- Native Wayland.
- XWayland.
- HDR.
- MangoHud.
  - Open v0.1.0 release requirement. Resolve the selected MangoHud monitoring
    GPU automatically inside the UMU runtime, including when its device
    visibility or order differs from the host. The release workflow must
    work without user-supplied logs.
- GameMode.
- DXVK HUD.
- FPS limits.
- WineD3D.
- Synchronization mechanisms.
- Debug logging.
- FSR upscaling.
- FSR 4 upgrade.
- Supported FSR model selection.
- Frame Generation.
- OptiScaler.
- Custom environment variables.

Do not expose unsupported options as functional.

### Graphics integration strategy

Prefer exactly two primary graphics integrations:

1. Proton's native graphics and FSR upgrade functionality.
2. OptiScaler.

Use existing GE-Proton functionality for supported FSR DLL acquisition and replacement.

Use OptiScaler's bundled or officially supported components for additional upscaling and frame-generation capabilities.

Research current upstream documentation before implementation.

Do not implement independent managers for Fakenvapi, Nukem, OptiFG, XeSS, OptiPatcher, AMD FSR DLLs, DXVK, or VKD3D when their functionality is already provided by the primary components.

Only introduce additional integrations when a verified requirement cannot be satisfied by the existing components.

Do not implement a custom frame-generation engine or GPU spoofing engine.

Distinguish upscaling from frame generation.

Detect GPU capabilities and expose only applicable options.

Account for RDNA 3 FSR 4 INT8 support and experimentally supported alternatives, without assuming universal compatibility.

Use data-driven compatibility profiles rather than game-specific Python modules.

Avoid overlapping graphics modification mechanisms unless compatibility has been verified.

### Safe game modifications

- Require explicit authorization before game file modifications. Show affected files and conflicts before applying changes.
- Use trusted upstream release sources.
- Verify download integrity where upstream verification is available.
- Validate archive extraction paths.
- Respect third-party licenses.
- Maintain file ownership manifests.
- Back up original files.
- Detect existing modifications and conflicts.
- Support complete rollback.
- Preserve unrelated game files.
- Avoid reinstalling components on every launch.
- Never enable DLL modifications automatically for anti-cheat games.
- Report unknown or unverified compatibility explicitly.

Use the [shared safety infrastructure](architecture.md#component-and-user-data-safety) for all providers.

### Desktop integration

Implement optional, independent adapters for supported file managers:

- Nautilus
- Dolphin
- Thunar
- Nemo
- Caja
- PCManFM-Qt
- Additional file managers where supported

Research COSMIC Files integration.

Use Freedesktop application entries and MIME integration as a general fallback.

Do not make any desktop-specific integration a mandatory core dependency.

### Distribution support

Target native installation across Linux distributions, including:

- Arch Linux and derivatives.
- Debian and Ubuntu derivatives.
- Fedora and RPM-based distributions.
- Other compatible Linux distributions.

Provide AUR, DEB, RPM, and a suitable general installation method.

Document actual validation status. Never claim support for environments that have not been verified.

Flatpak must not be required.

See the [architecture guide](architecture.md) for boundaries and decisions requiring validation.
