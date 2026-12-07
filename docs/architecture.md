# Architecture

The Python core owns launch requests, effective settings, executable identity, prefix policies, and capability decisions. GTK and the CLI call the same use cases. Keep PyGObject imports inside the GUI package so the CLI and portable tests can run without GTK.

## Proposed repository structure

```text
pyproject.toml                  Canonical project and tooling metadata
src/protonrun/
  core/                         Models, policies, and use cases
  launch/                       UMU and direct Proton adapters and process supervision
  prefixes/                     Prefix inspection, ownership, backups, and leases
  infrastructure/               Shared filesystem and runtime operations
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
scripts/                        Architecture, documentation, and package validation
docs/                           Product, engineering, and release documentation
```

The current tree contains core models, XDG storage, a development launch entry point, installed Proton discovery, prefix management, portable tests, and validation scripts. See [settings and profiles](storage-and-profiles.md) for the implemented interfaces. The remaining layout is proposed. Create modules and directories when their first responsibility is implemented.

## Dependency direction

Entry points assemble concrete adapters and invoke core use cases. Adapters implement interfaces at the core boundary and share infrastructure for operations such as process execution, locking, and verified downloads. Core modules depend on Python and other core modules with an acyclic dependency graph. Desktop integrations invoke the public CLI and remain optional. Each adapter is independently replaceable and testable.

Storage, launch diagnostics, and prefix management reuse the filesystem operations in `infrastructure`. The CLI and launch adapter share its source-checkout detection. This layer depends only on itself and the standard library. The adapter-to-adapter restriction still applies.

Both launch backends consume the same validated request. Each translates prefix settings into its own upstream contract. Use XDG locations for ProtonRun-managed files and normalized absolute paths for profile identity. Persist versioned configuration atomically. Treat existing prefixes and user files as externally owned unless an explicit operation establishes ownership.

Graphics capability decisions combine the selected Proton version, session, GPU, and verified upstream support. Keep compatibility data outside game-specific Python modules. Use Proton-native graphics and OptiScaler as the primary integration paths. Record operations that modify game files so rollback can restore originals and preserve unrelated files.

The graphics adapter observes sysfs, an optional Vulkan diagnostic, and local
session and tool evidence. The CLI composes its typed result with the selected
launch adapter. Graphics providers have no dependency on launch or storage.
The launch environment boundary validates provider keys, and the supervisor
continues to own the resulting process family. See
[development graphics](development-graphics.md).

See [technical decisions](technical-decisions.md) for proposed prerequisites
and [upstream research](upstream-research.md) for open compatibility questions.

## Architecture measurement

Run the checks over every tracked first-party Python file, including tests,
fixtures containing executable Python, packaging helpers, and development scripts.
Include extensionless or differently named Python entry points identified by
their shebang or explicit CI inventory. Apply the same applicable metrics to
first-party scripts in other languages using a pinned parser and document its
syntax mapping before introducing them. Count handwritten templates and
generators. Exclude only identified machine-generated outputs and unmodified
third-party code using an explicit path inventory reviewed in CI. A generated
file with handwritten logic is included. Report exclusions in the check output.

- **Files.** Count physical lines after normalizing CRLF and CR to LF. Include
  blank lines, comments, docstrings, multiline strings, decorators, and an
  unterminated final line. A final newline terminates its line. An empty file
  has zero lines.
- **Functions, methods, and classes.** Count from the first decorator's starting
  line (including its `@`) or the definition's starting line through the last
  line of its AST node, inclusive. Include interior whitespace, comments,
  docstrings, and nested definitions. Blank lines and comment-only lines after
  the final statement fall outside the AST span. Check async functions and
  nested definitions independently.
- **Cyclomatic complexity.** Use a pinned Radon release and its default Python
  decision rules with assertions enabled. Use each function or method block's
  reported score. Evaluate nested functions and nested classes recursively,
  and evaluate executable module and class bodies as separate blocks using the
  same visitor, excluding inner definition bodies. A class average does not
  replace individual block scores. The baseline is one.
- **Nesting depth.** Start each module, class body, and function body at zero.
  Each enclosing `if`, loop, `try` or `try*`, `with`, or `match` adds one.
  `elif` and sibling clauses of that statement stay at its level, including
  `else`, `except`, `finally`, and `case`. Async variants follow the same rules.
  In expressions count each comprehension generator and filter and each
  conditional expression as one additional level along its enclosed path.
  Boolean chains affect complexity. Definition boundaries reset nesting for
  their bodies, while decorators and defaults are measured in the enclosing
  scope.
- **Circular dependencies.** Build a directed graph of in-scope modules.
  Resolve absolute and relative internal imports, including package
  initializers executed during module loading and explicit submodule imports
  from packages. Include imports in functions, conditional branches, and
  `TYPE_CHECKING` blocks plus literal dynamic imports. Declare computed
  internal imports as explicit edges, and fail on an undeclared edge.
  Ignore interpreter re-entry into an already initializing ancestor package
  when resolving an implicit parent load. Explicit self-imports and strongly
  connected components with more than one node fail the zero-cycle check.

The [limits](../AGENTS.md#strict-modularity-requirements) are unchanged.
Targets guide review and maxima are inclusive CI gates. Pin checker versions
and test the rules with examples at and beyond each boundary, including
generated-file exclusions and relative imports.

### Enforcement implementation

The unified gate invokes `scripts/architecture.py` against Git-tracked
files and non-ignored local additions. The Python inventory recognizes
`.py`, `.pyw`, `.pyi`, Python shebangs, and paths declared in
`python-entry-points`. Register generated and third-party exclusions by exact
repository-relative path under `tool.protonrun.architecture` in
`pyproject.toml`. Keep exclusions reviewable. The gate reports exclusions
and rejects stale inventory entries. First-party non-Python scripts require a
pinned parser and a documented equivalent before they can pass the gate.

Python measures come from the standard AST and the pinned Radon visitor.
The import gate resolves static imports and direct calls to
`importlib.import_module` and `__import__`, including aliases introduced by
import statements. Literal names work inside functions and branches.
Relative calls can use a literal package, `__package__`, or a literal
`__import__` level. Keep loader bindings stable throughout the file.
Assignments of loader references, shadowed loader aliases, reflective
access through a bare loader module, wildcard imports, and unpacked
loader arguments fail the gate. Arbitrary runtime reflection is outside
the static analysis model and must be avoided.

For a computed call, declare a nonempty list of all possible destinations
under `tool.protonrun.architecture.dynamic-imports."<repository-relative file>"`
in `pyproject.toml`, keyed by the quoted positive source line number.
Each line must contain exactly one recognized dynamic import. Destinations
must be unique absolute names of inventoried modules. Use literal imports
for third-party modules. Declarations on literal calls, missing files,
non-call locations, and excluded sources fail. All declared and literal
edges go through the same dependency rules. Review that the declared list
covers every runtime destination.

The dependency graph rejects cycles, reverse dependencies from core, and
cross-adapter dependencies. Only `protonrun.gui` may import graphical
libraries, even when an offending module is unused. Core and CLI also
reject transitive graphical dependencies. Adding an application layer
requires an explicit dependency policy. CLI and GUI entry points can
assemble adapters that depend on core. Qualitative rules such as single
responsibility and avoidance of dead or duplicate logic also require review.

## Component and user data safety

Use shared infrastructure for all providers. Provider adapters supply source
metadata, supported layouts, integrity information, and installation plans.

1. **Download.** Stage partial artifacts outside published versions. Persist
   source identity, expected size and integrity data, and validators such as
   ETags. Resume only if the remote object matches and its range response is
   valid. Otherwise discard the partial artifact and restart. Verify the
   complete artifact against upstream checksums or signatures when available.
   Record provenance and verification status before extraction.
2. **Extract.** Preflight archive entries in a private staging directory.
   Reject absolute paths, drive or UNC paths, traversals, duplicate or
   colliding destinations, special device entries, and unsupported hard links.
   Validate symbolic links against the staging root, including chained
   targets, cycles, and symlink ancestors. Reject links that escape or
   redirect writes. Enforce entry, size, and expansion limits. Use
   directory-relative no-follow operations when writing under mutable paths.
3. **Publish.** Stage and validate a complete immutable version on the target
   filesystem. Flush files and directory metadata before atomic publication.
   Change the active-version pointer atomically only after validation. Keep the
   previous version available for rollback and preserve pins and active users.
4. **Lock.** Share locks across launchers, updates, rollbacks, removals, and
   prefix operations by canonical resource identity. Acquire multiple locks in
   a consistent order. Recheck state under lock and hold an appropriate
   lease while a supervised process uses a component or prefix. Surface
   contention and account for external tools that do not honor ProtonRun locks.
5. **Authorize and apply.** Present the exact game directory, proposed file
   operations, versions, conflicts, and rollback plan. Obtain explicit approval
   for that plan and revalidate it under lock. Track ownership with a manifest
   of canonical relative paths, original hashes, installed hashes, backups, and
   component versions. Treat unknown or externally changed files as conflicts.
   Back up originals before mutation and record durable transaction intent.
   Stage same-filesystem replacements, publish each file atomically, and
   commit the manifest only after the entire transaction succeeds.
6. **Recover.** Treat a multi-file change as a journaled transaction with
   recovery, since filesystem rename is atomic per entry. On failure or
   restart, inspect the journal and restore recorded originals or remove newly
   created files only when their identity still matches the transaction.
   Preserve unrelated or externally changed files, keep backups available,
   and report conflicts that make automatic recovery unsafe. Block overlapping
   operations while recovery is pending. Reuse verified installed files across
   launches.
