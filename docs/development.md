# Development

Keep stable work on `main` and ongoing development on `dev`. Use focused
English commits and follow the [repository instructions](../AGENTS.md). Read
the [product specification](product-specification.md) before making changes.
Update tests, documentation, dependencies, and packaging alongside behavior
changes. Verify upstream-dependent behavior against the target versions.

## Setup

Use Python 3.11 or newer. From the repository root, create a private
development environment and install the pinned direct tooling dependencies.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m scripts.validate
```

The editable install registers the version command inside the virtual
environment. Invoke `.venv/bin/protonrun --version` explicitly when you
already have a command with that name. Development dependencies live in the
`dev` extra. The minimal package has no mandatory runtime dependencies.

From the repository root, `PYTHONPATH="$PWD/src" python -m protonrun.cli` runs the
CLI directly with Python 3.11 or later. Source execution reads the version and
description from `pyproject.toml`, while installed execution uses distribution
metadata generated from that file. The launch supervisor still starts in Python
isolated mode and loads source modules from the checkout that supplied the CLI.

## Quality gates

Run `python -m scripts.validate` from the repository root in an activated
development environment. The command checks repository build artifacts,
[architecture constraints](architecture.md#architecture-measurement), dependency
boundaries, Markdown links and headings, Ruff formatting and linting, Mypy,
the README limit of 150 physical lines, the full portable Pytest suite
with Coverage.py, Git whitespace, and Python distribution validation.
The README target of 80–120 lines guides review. Failed checks exit nonzero.
The build runs in temporary storage and verifies the installed wheel's version against
`pyproject.toml`. [Packaging and release](packaging-and-release.md)

Run `python -m pytest` for the portable tests alone or
`python -m coverage run -m pytest` followed by `python -m coverage report`
for statement and branch coverage. The report enforces an initial 80%
combined coverage floor configured in `pyproject.toml`. When coverage
falls, review which behavior lost coverage and add regression tests for
meaningful unchecked paths. Keep the floor at or above 80% unless an
explicit maintainer decision changes the policy. Raise it when a sustained
baseline supports a tighter gate. Review the missing-line report for
architecture and package checks even when the aggregate passes.

Architecture fixtures exercise successful and failing cases at every maximum, cycles, and GUI dependency boundaries.

All GitHub Actions workflows are manual-only and use `workflow_dispatch` as
their sole trigger. Commits, pushes, pull requests, merges, and schedules never
start CI automatically. Dispatch requires explicit maintainer approval.
Run the full validation suite locally before committing. The manual Validate
workflow runs the same suite on Linux with Python 3.11, 3.13, and 3.14. It has
read-only repository permissions. It defines no publication job. Checkout
and setup-python use the Node.js 24 runtime and require runner 2.327.1 or
newer. The workflow uses GitHub-hosted Ubuntu runners, keeps checkout
credentials disabled, and has no Docker action that needs persisted Git
credentials. [Checkout v6.0.0](https://github.com/actions/checkout/tree/v6.0.0) · [Setup Python v6.0.0](https://github.com/actions/setup-python/releases/tag/v6.0.0)

Proton, GTK, GPU, desktop, native-package, and About dialog checks require
implementation and representative systems. External documentation URLs are
reviewed separately. CI checks repository-relative links and heading anchors
without relying on remote documentation hosts.
