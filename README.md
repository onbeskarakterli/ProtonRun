# ProtonRun

ProtonRun is a lightweight Linux launcher in development for running Windows
executables with Proton. It will provide a native graphical interface and a
command-line interface with a shared set of launch settings.

The repository contains the product specification, portable quality checks,
and a development launch command for installed Proton builds. The graphical
launcher and final command-line interface are under development.

## Installation

Installation instructions will accompany the first release. The planned native
package formats are:

| Distribution family | Planned installation |
| --- | --- |
| Arch Linux and derivatives | AUR |
| Debian, Ubuntu, and derivatives | DEB package |
| Fedora and compatible distributions | RPM package |
| Other compatible Linux distributions | General installation method |

The [packaging and release guide](docs/packaging-and-release.md) describes how
these packages will be validated. Distribution compatibility is pending
validation on clean systems.

### Planned runtime requirements

The graphical launcher will use GTK4 and Libadwaita. The CLI will run without
graphical libraries. The planned launch workflow supports both UMU Launcher
and direct Proton, with reuse of compatible Proton installations. ProtonRun
will work independently of GNOME, Steam, Heroic, and Lutris.

## Usage

The planned workflow starts by selecting a Windows executable in the launcher,
passing its path to the CLI, or opening it from a supported file manager. You
will be able to choose a Proton version and launch backend, adjust settings such
as arguments and working directory, and inspect diagnostics after a launch.

ProtonRun will remember launch settings by executable path and restore them
automatically. You will be able to reset a profile to defaults. A shared prefix
will be the default, with custom and isolated prefixes available when needed.

From the repository root, run `PYTHONPATH="$PWD/src" python -m protonrun.cli --version`
with Python 3.11 or later. The source CLI runs without pip or a virtual environment. The
[development launch guide](docs/development-launch.md) covers testing installed
UMU and direct Proton and records the maintainer's Arch Linux results.
Use the [development graphics guide](docs/development-graphics.md) for hardware
inventory and read-only launch planning.

## Features

The initial release is planned to include:

- A native GTK4 and Libadwaita launcher, plus a CLI with Bash completion.
- UMU and direct Proton launch backends.
- Per-executable settings, recent applications, and launch diagnostics.
- Proton discovery, version selection, installation, and rollback.
- Graphics settings based on the selected Proton version and available hardware.
- Optional file manager actions and Freedesktop Open With integration.
- Native Linux packaging and support for Wayland and X11.

The [product specification](docs/product-specification.md) lists the full initial
release scope, including prefix handling and rollback for supported game file
modifications. AMD, NVIDIA, and Intel are target GPU vendors. Individual
graphics options depend on verified upstream support and hardware capability.

## Documentation

- [Product specification](docs/product-specification.md) covers the initial
  release scope and compatibility requirements.
- [Architecture](docs/architecture.md) describes proposed component boundaries,
  the repository layout, and open design decisions.
- [Development guide](docs/development.md) covers the contribution workflow,
  tests, and quality checks.
- [Packaging and release](docs/packaging-and-release.md) defines native package
  targets, metadata synchronization, and release validation.
- [Settings and profiles](docs/storage-and-profiles.md) describes the storage
  API, settings precedence, and prefix policy.
- [Existing installations](docs/existing-installations.md) covers Proton discovery,
  prefix adoption, and command coexistence.
- [Upstream research](docs/upstream-research.md) records checked versions and
  pending compatibility validation.
- [Engineering instructions](AGENTS.md) record the permanent repository rules.

## License

Phase 1 uses [GPL-3.0-or-later](LICENSE), subject to maintainer approval.
Third-party components retain their respective licenses.
