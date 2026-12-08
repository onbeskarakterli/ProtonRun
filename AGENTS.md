# ProtonRun engineering instructions

These rules apply across this repository to every development, maintenance, refactoring, testing, packaging, and release task. Write all source code, comments, UI strings, logs, documentation, commit messages, and release notes in English.

## 1. Product philosophy

ProtonRun must remain lightweight, native, highly modular, and independent of desktop environments and Linux distributions.

- No stores.
- No accounts.
- No artwork or cover downloads.
- No telemetry.
- No unnecessary background services.
- No mandatory per-application prefixes.
- No unnecessary dependencies.
- No duplicated upstream functionality.
- No unnecessary abstractions.
- No hardcoded user-specific paths.

The application should focus on launching Windows executables with Proton and simplifying compatibility and graphics configuration.

## 2. Technology stack

- Python
- GTK4
- Libadwaita
- PyGObject
- UMU Launcher
- Direct Proton as an alternative launch backend
- XDG and Freedesktop standards
- Native Linux packaging

The application must not require GNOME, Steam, Heroic, or Lutris.

The application core and CLI must remain independent of graphical user interface dependencies.

Support both Wayland and X11.

Target AMD, NVIDIA, and Intel GPUs.

## Forward compatibility and capability detection

- Prefer capability-based detection over hardcoded version restrictions.
- Do not reject newer dependency versions solely because they have not been explicitly listed.
- Validate supported interfaces, options, argument values, and runtime capabilities.
- Use version-specific restrictions only when justified by documented compatibility differences.
- Centralize upstream compatibility logic in dedicated adapters.
- Prefer stable upstream interfaces over internal implementation details.
- Handle missing or changed capabilities gracefully without disabling unrelated functionality.
- Add regression tests for older, current, newer, and unknown dependency versions.
- Avoid requiring source code changes for routine upstream updates whenever technically possible.
- Never assume that a newer version is compatible without sufficient evidence.

## 3. Strict modularity requirements

Modularity is mandatory.

Enforce the following limits:

| Metric | Target | Maximum |
|---|---:|---:|
| Python source file | 100–250 lines | 400 lines |
| Function or method | 10–30 lines | 60 lines |
| Class | 50–150 lines | 250 lines |
| Cyclomatic complexity | 1–8 | 10 |
| Nesting depth | 1–2 | 3 |
| Circular imports | 0 | 0 |

Apply equivalent standards to tests and development scripts.

Do not bypass these limits through artificial file splitting, excessive abstraction, or suppression rules.

Refactor responsibilities before limits are exceeded.

Exceptions require explicit maintainer approval.

Enforce:

- Single responsibility.
- Clear module boundaries.
- Unidirectional dependencies.
- Explicit interfaces.
- Dependency injection where beneficial.
- Independent launch backends.
- Independent desktop integration adapters.
- Shared infrastructure for common operations.
- No god objects.
- No god files.
- No circular imports.
- No dead code.
- No duplicated business logic.
- No oversized utility modules.

UI code must never contain core business logic.

Every module must have a clearly defined responsibility and be independently testable.

## 4. Product specification

Maintain [the product specification](docs/product-specification.md) as the complete v0.1.0 scope.

All agreed features are required for the initial release. Do not silently postpone functionality to subsequent releases.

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
- Support existing prefixes without silently modifying or deleting them.

### Proton management

- Detect existing Proton installations.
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

## 5. Documentation requirements

Documentation must evolve alongside the actual implementation.

Every added, changed, or removed feature must update the affected documentation within the same development task.

Remove obsolete descriptions and references immediately.

Keep documentation modular and avoid duplicated information.

Generate reference material from canonical configuration and CLI definitions where practical.

Validate documentation links and CLI examples.

### README requirements

The README must remain concise and user-oriented.

Required order:

1. Short application description.
2. Installation.
3. Usage.
4. Features.
5. Documentation links.
6. License.

Target 80–120 lines. Maximum 150 lines.

Avoid:

- Long architectural explanations.
- Excessive badges.
- Marketing language.
- Duplicated documentation.
- Manually maintained version numbers.
- Extensive release history.
- Claims about unimplemented functionality.

Detailed documentation belongs under `docs/`.

## 6. Testing requirements

Tests must evolve together with the application.

For every feature addition, modification, removal, or bug fix:

- Update affected tests immediately.
- Add tests for new behavior.
- Remove obsolete tests for intentionally removed behavior.
- Add regression tests for bug fixes.
- Update affected imports, fixtures, mocks, and expectations.
- Review affected integration and packaging tests.
- Run the full test suite.

Tests must primarily validate observable behavior and public contracts.

Never retain tests referencing deleted code or obsolete behavior.

Never weaken, disable, delete, skip, or mark valid tests as expected failures simply to make CI pass.

Determine whether a failing test represents a real regression or an intentionally changed contract.

Use:

- Pytest.
- Ruff.
- Mypy.
- Coverage.py.
- Radon or equivalent complexity checks.
- Import Linter or equivalent architecture checks.
- Custom architecture tests.
- Packaging and metadata tests.

Enforce architectural limits automatically.

Separate hardware-dependent and desktop-dependent validation from portable unit tests.

Do not claim that tests passed unless they were actually executed successfully.

## 7. Version and metadata management

Use a single source of truth for application version and project metadata.

Use `pyproject.toml` as the canonical source.

The initial release target is 0.1.0.

Automatically derive or synchronize:

- Application version.
- About dialog version.
- CLI version.
- Python package metadata.
- PKGBUILD.
- .SRCINFO.
- DEB metadata.
- RPM metadata.
- AppStream metadata.
- Relevant desktop metadata.
- Release artifact names.
- Git tag and GitHub release version.

Centralize application name, ID, description, license, homepage, repository URL, issue URL, maintainer information, and executable name.

Distribution-specific package revisions must remain distinct from the application version.

Do not manually duplicate version numbers across unrelated files.

## 8. Packaging and release requirements

Automate release preparation and validation.

Every release must:

1. Validate canonical metadata.
2. Synchronize package metadata.
3. Run all applicable tests and quality checks.
4. Build from the intended clean source revision.
5. Use isolated build and output directories.
6. Exclude stale artifacts.
7. Verify package filenames and embedded metadata.
8. Verify actual package contents.
9. Verify dependencies.
10. Verify the source revision and checksums.
11. Install packages in clean test environments.
12. Verify installed application and CLI versions.
13. Verify About dialog metadata.
14. Validate Git tags and release versions.
15. Verify published artifacts and AUR metadata after publication.

A successful build alone is insufficient.

Any metadata mismatch, stale artifact, failed test, or missing mandatory validation must block publication.

Never publish an old package under a new release.

Never include caches, user settings, saves, downloaded binaries, or temporary development files in release artifacts.

Publication, tagging, merging into main, and AUR submission require explicit maintainer authorization.

## 9. Repository workflow

- `main` is the stable branch.
- `dev` is the development branch.
- Keep commits focused and descriptive.
- Do not merge unverified changes into main.
- Do not bypass CI.
- Do not commit credentials or personal data.
- Do not leave obsolete code or temporary artifacts.
- Clean up technical debt introduced by the current task before completion.

## 10. Definition of Done

A development task is complete only when all applicable requirements are satisfied:

- Requested functionality implemented.
- Affected modules reviewed.
- Obsolete code removed.
- Architecture constraints verified.
- Existing tests synchronized.
- New tests added where applicable.
- Regression tests added for bug fixes.
- Full test suite executed.
- Formatting and lint checks executed.
- Static type checks executed.
- Documentation synchronized.
- README updated when necessary.
- Dependencies reviewed.
- Packaging reviewed.
- Version metadata verified.
- Temporary artifacts removed.
- Final diff reviewed.
- Limitations and unverified behavior reported.

Code, tests, documentation, and packaging must evolve together.

Never hide blockers, failing tests, skipped validation, or technical debt.
