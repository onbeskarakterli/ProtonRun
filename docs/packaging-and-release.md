# Packaging and release

Provide native AUR, DEB, RPM, and a general Linux installation method. Verify installed behavior on representative clean systems and record actual results. Keep the application core and CLI independent of GTK and desktop-specific integration. Flatpak is optional.

See [native packaging research](technical-decisions.md#native-packaging-requirements) for distribution-specific inputs and remaining validation.

## Canonical metadata

Define the version and shared project metadata in `pyproject.toml` when implementation begins. Record the name, application ID, description, license, homepage, repository URL, issue URL, maintainer information, and executable name. Generate or validate every downstream copy against these values.

| Consumer | Required synchronization |
|---|---|
| Application, Python distribution, CLI, and About dialog | Application version and relevant project metadata |
| AUR | PKGBUILD and .SRCINFO |
| DEB and RPM | Native package metadata and dependencies |
| Desktop and AppStream | Application identity and applicable metadata |
| Release | Artifact names, Git tag, GitHub release version, and checksums |

Keep distribution package revisions distinct from the application version.

## Release gates

1. Validate canonical metadata and synchronize generated inputs.
2. Run all applicable tests, formatting and lint checks, type checks, and architecture checks.
3. Build from the intended clean Git revision using isolated build and output directories. Verify the source revision and checksums.
4. Check artifact filenames, embedded metadata, package contents, and declared dependencies. Exclude stale outputs, caches, downloaded binaries, settings, saves, and temporary files.
5. Install the packages in clean test environments. Confirm the installed CLI and application versions, About dialog metadata, and relevant desktop entries.
6. Verify that the Git tag and GitHub release version match canonical metadata.
7. Obtain explicit maintainer authorization before tagging, merging into `main`, publishing a release, or submitting to AUR.
8. Verify published artifacts and AUR metadata after publication.

A mismatch, stale output, failing test, or missing mandatory validation blocks publication. The repository foundation contains no packages or release artifacts.
