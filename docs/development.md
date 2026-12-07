# Development

Keep stable work on `main` and ongoing development on `dev`. Use focused English commits. Keep credentials, personal data, build products, and downloaded binaries out of version control. Follow the [repository instructions](../AGENTS.md) for every change.

## Working on a feature

1. Confirm the behavior in the [product specification](product-specification.md) and check the [architecture boundaries](architecture.md).
2. For upstream-dependent behavior, verify the documented contract and record the versions and environments checked.
3. Implement and test the public contract. Keep UI presentation and core decisions in their respective modules.
4. Update affected tests, documentation, dependencies, and packaging within the same change.
5. Run the full suite and applicable validation. Review the diff and report failures, skipped checks, and unverified environments.

## Testing and quality gates

Use Pytest for behavior, integration, and packaging tests, Coverage.py for coverage, Ruff for formatting and linting, and Mypy for static typing. Use Radon or an equivalent complexity checker, Import Linter or an equivalent dependency checker, and custom architecture tests for remaining limits. Enforce file, function, class, nesting, complexity, and dependency limits from [AGENTS.md](../AGENTS.md) in CI using the [architecture measurement rules](architecture.md#architecture-measurement).

Portable tests exercise public contracts through injectable boundaries for processes, storage, and services. Keep real Proton, GTK, file manager, GPU, and packaging checks identifiable by their prerequisites. Report the actual matrix exercised. Changes to behavior need corresponding tests, and fixes need regression coverage. Remove obsolete expectations only when the intended contract changes.

Automated tooling, test commands, and CI will be introduced with implementation. The foundation has no runnable test suite.
