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


## Phase 4 development status

Phase 4 implements hardware and session discovery, typed launch settings,
capability reporting and read-only launch planning for the development CLI.
The scoped settings cover Wayland and HDR, DXVK and VKD3D diagnostics,
WineD3D, synchronization, shader caching, HUDs, frame caps, GameMode, and
Gamescope. Results are specific to the tested tool, build, game, and system.
See [maintainer-confirmed Arch Linux results](development-graphics.md#arch-linux-compatibility-follow-up).

The Phase 4 closeout reviews the implementation, tests, documentation,
dependency boundaries, package requirements, and canonical metadata
against the Definition of Done. Portable quality gates cover the
implementation. The hardware evidence covers the configurations listed
in the validation record. Automatic UMU monitoring now uses PCI selection,
and the maintainer verified the escaped selector on MangoHud 0.8.4. Further
runtime combinations remain unverified. [Monitoring limits](advanced-graphics.md#optional-umu-inventory-diagnostic)

These items remain open:
- End-to-end HDR output still needs independent verification.
- The intermediate Gamescope output buffer has yet to be measured independently.
- Gamescope frame limiting was ineffective in the tested setup. The
  maintainer confirmed ProtonRun-managed MangoApp launch separately.
  [Runtime results](development-graphics.md#protonrun-managed-mangoapp-and-frame-limiting)

The [product specification](product-specification.md) remains the release
scope. FSR upscaling and upgrades, supported model selection, game frame
generation and OptiScaler belong to the next graphics phase. The native
GUI, desktop integration, Proton installation and rollback, and native
packaging still have their own release acceptance work.

## Phase 5A game file operations

The provider-neutral modification foundation is documented in
[game file modification development](game-modification-development.md).
It covers approved file plans, ownership, integrity-checked local ZIP input,
atomic per-file publication, rollback, and interrupted-operation recovery.

## Phase 5B native FSR 4

The [native FSR 4 launch option](development-graphics.md#native-proton-fsr-4-upgrade)
uses the installed Proton runtime and its default model. The GE-Proton11-17
interface was reviewed on 2026-12-08. Local tests exercise the UMU and Direct
command environments. Live title activation, the resolved DLL and model, and
GPU and driver combinations still need runtime validation.

## Phase 5C native FSR 4 models

[Model selection and the typed indicator](development-graphics.md#native-fsr-4-model-and-indicator)
extend the native upgrade path. The GE-Proton11-17 Wine and pinned
dxil-spirv interfaces were reviewed on 2026-12-08. Local tests exercise
native and emulated paths with synthetic runtime and GPU evidence.
Real model activation, driver and title compatibility, and the DLL
resolved during a launch still need verification.

## Proposed Phase 5 sequence

1. **Verify upstream contracts.** Start with the existing
   [upstream research](upstream-research.md). Verify the selected releases,
   integrity and licensing evidence, file-write behavior, supported hardware,
   and title/API requirements. Separate fullscreen scaling, temporal
   upscaling, model selection, and frame generation in the capability model.
2. **Add the Proton-native adapter.** Resolve fullscreen FSR and compatible
   GE-Proton FSR upgrades, keeping DLL acquisition with GE. Default to automatic
   model selection. Offer explicit models only when the runtime, resolved DLL,
   selected device and driver support them. Report requested versus resolved
   versions when upstream can fall back.
3. **Establish shared transaction operations.** Implement verified acquisition,
   safe extraction, locking, ownership and conflict detection, explicitly
   authorized changes, and recovery before exposing installation or update
   operations. Use the existing filesystem primitives and the
   [component safety requirements](architecture.md#component-and-user-data-safety).
4. **Add the OptiScaler adapter.** Let the provider describe the supported
   upstream release, proxy, configuration, and bundled components. Implement
   install, configuration, update, and rollback through the shared operations.
   Evaluate frame generation separately for applicable titles and APIs. Assign
   one provider to overlapping hooks unless a combination has a verified
   loading and recovery contract.
5. **Validate the integrated paths.** Use synthetic failure and concurrency
   tests for transactions. Use representative games, GPU/driver combinations,
   and each supported backend for runtime checks. Record actual module origin,
   upscaling or frame-generation activation, fallback behavior, and cleanup.

### Phase 5 module boundaries and acceptance

Core owns typed preferences, capability decisions and operation plans.
Provider adapters interpret upstream contracts and emit launch contributions
or file plans. Shared infrastructure owns filesystem, download, locking and
recovery primitives. Storage persists versioned preferences and ownership
records. Entry points assemble the adapters, present previews, obtain
authorization and invoke operations. Launch adapters retain backend-specific
environment validation and supervision.

- A read-only preview identifies the provider, planned environment or file
  changes, conflicts, and unsupported or unknown combinations.
- Runtime verification demonstrates the expected upscaler, model and frame
  generation behavior independently on each combination marked supported.
  RDNA 3 INT8 and experimental model paths have separate evidence.
- Explicit authorization precedes file modification. Tests cover tampering,
  unsafe extraction, interrupted operations, concurrent requests, and rollback
  that restores originals while preserving unrelated game files.
- Anti-cheat titles never receive automatically enabled DLL modifications.
  Overlapping providers are rejected unless the combination is verified.
- Existing Phase 4 settings and launch behavior remain compatible. The full
  portable suite, architecture gates, and affected packaging checks pass.
  Hardware-only outcomes and unverified combinations are recorded separately.
