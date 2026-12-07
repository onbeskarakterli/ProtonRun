# Phase 1 technical baseline

Source review date **2026-12-07**. Phase 1 uses the baseline below for development, subject to maintainer approval. Version floors and planning decisions do not certify runtime compatibility. See [upstream research](upstream-research.md) for backend versions
and compatibility evidence.

| Proposal | Recommendation and trade-offs |
|---|---|
| GPL-3.0-or-later | Phase 1 records the SPDX expression in package metadata and includes the GPLv3 license text. Third-party binaries require their own rights review. [GNU GPLv3](https://www.gnu.org/licenses/gpl-3.0.html) |
| `io.github.onbeskarakterli.ProtonRun` | Recorded in canonical metadata. Verify uniqueness and use the exact ID in GTK, desktop entries, and AppStream when implemented. [Desktop Entry Specification](https://specifications.freedesktop.org/desktop-entry-spec/latest/) |
| Python 3.11 | Declared as the minimum Python version. Debian 12 supplies it. Ubuntu 22.04 and distributions whose default Python is 3.10 or earlier need a supported alternate Python and matching GI bindings, or a separately approved lower floor or distribution baseline. [Debian 12 index](https://deb.debian.org/debian/dists/bookworm/main/binary-amd64/Packages.xz) · [Ubuntu 22.04 index](https://archive.ubuntu.com/ubuntu/dists/jammy/main/binary-amd64/Packages.xz) |
| Hatchling | The Python distribution uses the `hatchling.build` PEP 517 backend. Verify offline distribution builds with native Hatchling and build requirements. Keep system GTK and GI dependencies in native packaging. [Hatchling source metadata](https://github.com/pypa/hatch/blob/master/backend/pyproject.toml) |
| `protonrun` | Python console entry point, currently limited to version and help. Existing user scripts remain outside the development environment. |
| JSON | The planned configuration format is UTF-8 JSON with a schema version and standard-library parsing. Validate duplicate keys, types, and unknown or future version handling. Stage migrations, preserve recoverable originals, and use locked atomic writes. [Python 3.11 JSON documentation](https://docs.python.org/3.11/library/json.html) |
| UMU default | The planned default, based on runtime provisioning and a documented CLI. Validate first-run network and runtime requirements, selected Proton builds, and prefix adoption. Prefer explicit selected Proton paths over implicit downloads when an existing installation is suitable. |
| Direct Proton alternative | Retain in the initial scope with build-specific validation and clear diagnostics for unsuitable runtime or Steam assumptions. |
| x86_64 first | The initial Linux host validation architecture. This decision does not establish support for other host architectures or every Windows executable bitness. Test both 32-bit and 64-bit Windows targets where supported. |
| `pyproject.toml` | Canonical for project metadata and the initial application version. Verify generated Python metadata now and derive future native metadata as described in the [release guide](packaging-and-release.md). |

## Recommended GUI floors

The planned GUI floors are **GTK 4.8, Libadwaita 1.2, and PyGObject 3.42.2**. These floors
fit the Debian 12 package baseline. Prefer APIs present at all three floors
and run a GUI smoke test on the floor before declaring support. Newer API
usage requires review of fallbacks or a maintainer-approved baseline change.
The CLI and core have no GTK, Libadwaita, or GI runtime dependency.

| Distribution source reviewed | Python | GTK | Libadwaita | PyGObject |
|---|---:|---:|---:|---:|
| Ubuntu 22.04 jammy amd64 main index | 3.10.4 | 4.6.2 | 1.1.0 | 3.42.0 |
| Debian 12 bookworm amd64 main index | 3.11.2 | 4.8.3 | 1.2.2 | 3.42.2 |
| Ubuntu 24.04 noble amd64 main index | 3.12.3 | 4.14.2 | 1.5.0 | 3.48.2 |

The table shows upstream version components from distribution indexes
retrieved on 2026-12-07. It establishes package availability. Test current
Fedora and Arch releases, derivatives, and the general installation method
before claiming support. [Jammy index](https://archive.ubuntu.com/ubuntu/dists/jammy/main/binary-amd64/Packages.xz) · [Bookworm index](https://deb.debian.org/debian/dists/bookworm/main/binary-amd64/Packages.xz) · [Noble index](https://archive.ubuntu.com/ubuntu/dists/noble/main/binary-amd64/Packages.xz) · [GTK 4.8 source](https://github.com/GNOME/gtk/tree/4.8.0) · [Libadwaita 1.2 source](https://github.com/GNOME/libadwaita/tree/1.2.0) · [PyGObject 3.42.2 source](https://github.com/GNOME/pygobject/tree/3.42.2)

## Native packaging requirements

- **Arch and AUR.** Use a PKGBUILD with source and integrity data, build and
  runtime dependencies, and a packaging function. Generate .SRCINFO from
  PKGBUILD and verify that both describe the same revision. Test in a clean
  Arch environment. [Arch PKGBUILD](https://wiki.archlinux.org/title/PKGBUILD) · [AUR submission guidelines](https://wiki.archlinux.org/title/AUR_submission_guidelines)
- **Debian and Ubuntu.** Declare build and binary dependencies in native
  control metadata, use the distribution's Python packaging tools, and
  validate desktop and GI dependencies in a clean amd64 install. Verify
  install, upgrade, and removal with package-manager ownership intact.
  [Debian Policy control fields](https://www.debian.org/doc/debian-policy/ch-controlfields.html) · [Debian Python Policy](https://www.debian.org/doc/packaging-manuals/python-policy/)
- **Fedora and RPM.** Use a spec with build requirements, runtime requirements,
  license metadata, and managed file lists. Evaluate Fedora's Python build
  macros with Hatchling and use the distribution GI and typelibs.
  [RPM spec source documentation](https://github.com/rpm-software-management/rpm/blob/master/docs/manual/spec.md) · [Fedora Python packaging](https://docs.fedoraproject.org/en-US/packaging-guidelines/Python/)
- **General installation.** Evaluate a user-level Python distribution for the
  CLI plus separately documented host packages and controlled desktop-file
  installation for the GUI. Verify compatibility with distribution GI
  bindings and avoid overriding distribution-managed Python or user scripts.
  [PyPA externally managed environments specification](https://packaging.python.org/en/latest/specifications/externally-managed-environments/)

The restricted research proxy blocked the Arch wiki and Fedora documentation
hosts. Confirm distribution-specific policy in the official references before
implementing package inputs. No package builds or installs were performed.

## Remaining approvals and validation

Approve the license, application ID, user-facing command and collision
policy, minimum versions, and initial validation matrix. Confirm editable
metadata such as maintainer identity before recording it. Test representative
existing installations, verify the current wrapper's command contract, assess
GPU and desktop combinations, and complete the release-specific third-party
rights review. Backend support and minimum GUI versions stay provisional
until those checks are run.
