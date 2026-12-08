# ProtonRun engineering instructions

These rules apply across this repository to every development, maintenance, refactoring, testing, packaging, and release task. Write all source code, comments, UI strings, logs, documentation, commit messages, and release notes in English.

## Product and engineering principles

Every development agent must read the [product specification](docs/product-specification.md) before working on the repository. It defines product functionality, technology constraints, and release scope. A scope change requires maintainer approval and an update to that specification.

Keep the application lightweight, native, modular, and independent of desktop environments and distributions. Avoid unnecessary dependencies and abstractions. Reuse upstream functionality and avoid hardcoded user-specific paths.

Investigate and implement viable upstream-supported solutions before falling back to an unavailable capability. Prefer automatic resolution and safe recovery where the evidence supports them. If a technical blocker remains, document the alternatives examined and the concrete evidence, and keep the unresolved functionality open. Preserve correctness, modularity, and system integrity.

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

## Strict modularity requirements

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

Apply the same limits to tests and development scripts. Follow the [architecture measurement rules](docs/architecture.md#architecture-measurement) and enforce them in local validation and in the manual GitHub Actions workflow.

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

## Component and user data safety

Use the [shared transaction infrastructure](docs/architecture.md#component-and-user-data-safety) for downloads, extraction, publication, locking, ownership tracking, and rollback. Require explicit user authorization before modifying game files or adopting changes to an existing prefix. Review upstream artifact integrity and licensing before enabling distribution.

## Documentation requirements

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

## Testing requirements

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

## Version and metadata management

Use a single source of truth for application version and project metadata.

Use `pyproject.toml` as the canonical source.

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

## Packaging and release requirements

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

## Repository workflow

- `main` is the stable branch.
- `dev` is the development branch.
- Keep commits focused and descriptive.
- Do not merge unverified changes into main.
- Run the full local validation suite before committing.
- All GitHub Actions workflows must use `workflow_dispatch` as their sole trigger. Commits, pushes, pull requests, merges, and schedules must never start CI automatically.
- Dispatch a workflow only with explicit maintainer approval.
- Do not commit credentials or personal data.
- Do not leave obsolete code or temporary artifacts.
- Clean up technical debt introduced by the current task before completion.

## Definition of Done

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
