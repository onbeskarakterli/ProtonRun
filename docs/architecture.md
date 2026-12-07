# Architecture

The Python core owns launch requests, effective settings, executable identity, prefix policies, and capability decisions. GTK and the CLI call the same use cases. Keep PyGObject imports inside the GUI package so the CLI and portable tests can run without GTK.

## Proposed repository structure

```text
pyproject.toml                  Canonical project and tooling metadata
src/protonrun/
  core/                         Models, policies, and use cases
  launch/                       UMU and direct Proton adapters
  storage/                      XDG paths and versioned profile persistence
  proton/                       Discovery, installation, and version lifecycle
  graphics/                     Capability discovery and graphics configuration
  modifications/                File ownership, backups, and rollback
  desktop/                      Optional file manager and Freedesktop adapters
  cli/                          Command-line entry point and argument definitions
  gui/                          GTK4 and Libadwaita presentation
tests/
  unit/                         Portable behavior and architecture tests
  integration/                  Backend, desktop, and system integration
  packaging/                    Metadata, content, and install checks
packaging/                      Native package inputs and desktop metadata
scripts/                        Metadata generation and release validation
docs/                           Product, engineering, and release documentation
```

This tree is a proposal. Create modules and directories when their first responsibility is implemented.

## Dependency direction

Entry points assemble concrete adapters and invoke core use cases. Adapters implement interfaces at the core boundary and share infrastructure for operations such as process execution, locking, and verified downloads. Core modules depend on Python and other core modules with an acyclic dependency graph. Desktop integrations invoke the public CLI and remain optional. Each adapter is independently replaceable and testable.

Both launch backends consume the same validated request. Each translates prefix settings into its own upstream contract. Use XDG locations for ProtonRun-managed files and normalized absolute paths for profile identity. Persist versioned configuration atomically. Treat existing prefixes and user files as externally owned unless an explicit operation establishes ownership.

Graphics capability decisions combine the selected Proton version, session, GPU, and verified upstream support. Keep compatibility data outside game-specific Python modules. Use Proton-native graphics and OptiScaler as the primary integration paths. Record operations that modify game files so rollback can restore originals and preserve unrelated files.

## Open decisions

- Choose a minimum Python version and build backend after checking native distribution toolchains and PyGObject availability.
- Confirm the application ID, executable name, maintainer identity, and SPDX license through maintainer review before populating canonical metadata.
- Verify UMU and direct Proton prefix layouts, shared locking boundaries, and Proton-switch compatibility using upstream documentation and representative existing prefixes.
- Define supported Proton release channels, artifact verification rules, and rollback behavior using upstream release metadata.
- Verify the per-backend GPU and graphics matrix, including RDNA 3 FSR 4 INT8, frame generation, anti-cheat handling, and conflicts between DLL modification paths.
- Confirm supported extension points for each target file manager, including COSMIC Files, and document the fallback when native integration is unavailable.
- Review licensing and redistribution terms separately for Proton, UMU, OptiScaler, and associated DLLs. Record permitted download and distribution methods before shipping integrations.
