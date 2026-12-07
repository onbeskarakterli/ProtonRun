# Development launch

Phase 3 exposes a development launch command on x86_64 Linux. Use a project
virtual environment and an installed Proton build. The command keeps the
existing system `protonrun` wrapper intact.

## Arch Linux examples

From the checkout, use the standard [development setup](development.md#setup).
With an installed `umu-run` on PATH (the checked contract is UMU 1.4.4) and an existing numbered Proton release
installed at a path you select, try a separate test prefix first.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/protonrun --version
read -r -p 'Absolute path to the installed Proton directory: ' proton
read -r -p 'Absolute path to a test Windows executable: ' exe
.venv/bin/protonrun launch --inspect --isolated --proton "$proton" "$exe"
.venv/bin/protonrun launch --isolated --proton "$proton" "$exe"
```

For direct Proton use a real Steam client directory containing `steam.sh`
and a different disposable prefix. An installed client directory is
required for the checked direct contract. Steam need not be running.

```bash
read -r -p 'Absolute path to the Steam client directory: ' steam
scratch="$(mktemp -d)"
.venv/bin/protonrun launch --backend direct --steam-client "$steam" \
  --proton "$proton" --managed-prefix --compat-root "$scratch/compat" "$exe"
```

Put launch options before the executable and application arguments after
it, optionally separating them with `--`. `--cwd` selects a directory.
A supplied list of application arguments or `--env NAME=VALUE` entries
overrides that collection from the saved profile. Use private configuration
for secret values to keep them out of shell history and process arguments.

For an existing prefix, use `--inspect --compat-root "$existing"` with the
same backend and Proton selection you intend to use. For the maintainer's
example layout, `"$HOME/Games/ProtonRun"` is the compatibility root and its
`pfx/` child is the Wine prefix. Review the paths and the upstream changes
before inserting the reported `--approve-prefix` token before the
executable. Use `--adopt-prefix` with its separate token only when you
intend to give ProtonRun managed ownership. Use `--managed-prefix` when
selecting that custom location as managed in subsequent launches. Request a fresh inspection if
the prefix or selected backend changes. Keep Steam and other launchers
away from the selected prefix while this workflow runs.

## Discovery and selection

ProtonRun searches explicit `--search-root` entries, the
`proton_search_paths` configuration array, the managed Proton directory,
`$XDG_DATA_HOME/proton`, and the conventional Steam compatibility tool
and `steamapps/common` directories under the XDG Steam location and
`~/.steam/{steam,root}`. Add other Steam library locations explicitly.
Each root is either an installation or a parent scanned one level deep.
Discovery reads metadata and the installed layout. It executes no
candidate and creates no files.

The current inventory recognizes numbered Proton, GE-Proton, and
UMU-Proton builds with a timestamped `version` file, executable entry
point, Wine runtime, and declared prefix schema. An absolute canonical
installation path is the identity. Display versions can be duplicated.
Aliases to the same installation are deduplicated. A pinned version
requires exactly one matching installation, and an unavailable or
incompatible pin stops selection. Automatic selection chooses the highest
compatible numeric version components, preferring the non-GE family on
equal numbers and using discovery order for any remaining tie.
See [settings precedence](storage-and-profiles.md#identity-and-effective-settings).

## Backend contracts and limits

- **UMU** is the default. The adapter passes an absolute `PROTONPATH`,
  the inspected compatibility root in `WINEPREFIX`, and
  `PROTON_VERB=waitforexitandrun`. It accepts recognized Proton tool
  manifests for Steam Linux Runtime app IDs 1391110, 1628350, and 4183110.
  A selected absolute Proton path avoids UMU's token-based Proton download.
  UMU can still provision or update its container runtime and launcher
  data on first use and may need network access. It can write cache
  directories, compatibility metadata, and user links in the prefix.
  [UMU 1.4.4 launch source](https://github.com/Open-Wine-Components/umu-launcher/blob/1.4.4/umu/umu_run.py)
- **Direct Proton** passes `STEAM_COMPAT_DATA_PATH` and the real
  `STEAM_COMPAT_CLIENT_INSTALL_PATH` to the Proton executable with
  `waitforexitandrun`. It requires an installed Wine runtime, a real
  nested `pfx` layout, a client directory, and host Python on PATH. The
  host must provide compatible libraries for the selected build. The
  adapter cannot certify ABI compatibility or an application's Steam
  runtime requirements. Use opt-in raw output to diagnose host loader
  failures. [Valve Proton 10.0 source](https://github.com/ValveSoftware/Proton/blob/e91ca2be0df2cef4c230cbbc0b86604d73a0bbf6/proton)
- Both backends require a prepared bundled default prefix. Builds with
  legacy `dist` or SteamPipe fixup files remain discoverable with
  execution disabled, since the reviewed Proton scripts can modify those
  installations. No installer or updater is invoked by ProtonRun.
  [GE-Proton11-17 source](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/proton) · [GE x86_64 manifest](https://github.com/GloriousEggroll/proton-ge-custom/blob/GE-Proton11-17/toolmanifest_x86_64.vdf)

## Ownership, compatibility, and leases

Inspection distinguishes missing or empty roots, nested prefixes,
standalone Wine layouts, a standalone `pfx -> .` link, and ambiguous or
incomplete layouts. Direct Proton requires a real nested `pfx`.
UMU can use nested or standalone layouts. Escaping or ambiguous `pfx`
links are rejected. Managed initialization creates only empty directories
and a private ownership marker. The backend performs Wine initialization.
A custom root outside the managed area needs an existing parent.

An existing directory stays external until ownership is verified using
a private authenticated record bound to its canonical paths, physical
directory identities, and matching on-disk marker. A config label alone
provides no evidence. External approval covers the exact operation,
backend, build, paths, and inspected tree state. Before approved launch or
adoption, ProtonRun creates a private disk snapshot of the prefix under
`$XDG_STATE_HOME/protonrun/prefix-records/backups` and checks for changes.
Snapshots preserve symbolic links as links and do not capture their targets
outside the prefix. Keep separate backups of those targets. ProtonRun
does not automatically prune prefix backups or restore a snapshot.
Adoption adds ownership evidence after backup without moving user files.
Local state and the prefix are assumed to remain under the user's control.

Unrecognized schemas, incomplete layouts, and switching a bound prefix to
a different backend, build, or installation are rejected. A previously
external prefix must match the selected script's declared prefix schema.
That match is a compatibility check for the observed layout, not a
guarantee that the game or its existing Wine data will work.

Canonical path and directory device/inode locks serialize cooperating
ProtonRun launches that share the same state directory. Proton's execution verb waits before launching, so a
dedicated Linux subreaper holds the lease through the supervised process
family lifetime, including reparented descendants. Cancellation signals
supervised children and escalates for stubborn children. An interruption
without confirmed shutdown leaves private path and inode `.busy` records. Review
whether the prefix is idle before removing any stale records reported
by the command. Locks coordinate ProtonRun, not Steam, Wine sessions
started elsewhere, or different mount namespaces. A replacement path can
invalidate previous ownership or approval. Keep the chosen path stable
through execution.

## Environment, logs, and history

Effective settings override inherited environment values. Conflicts with
backend-owned variables are rejected, and the adapter sets required
variables last. Reserved names include `PATH`, `HOME`, `XDG_DATA_HOME`,
Wine loader and prefix paths, Steam application IDs, `GAMEID`, `STORE`,
`RUNTIMEPATH`, Python loader paths, and the `STEAM_COMPAT_`, `PROTON_`,
`UMU_`, and `PRESSURE_VESSEL_` families. The adapter preserves the host's
PATH, HOME, and XDG data location. It removes conflicting inherited
runtime values and does not change the parent environment.

Diagnostics use private JSON files under
`$XDG_STATE_HOME/protonrun/logs`. They record executable, backend,
installation identity and version, working directory, prefix locations,
startup status, cancellation, and exit status. They omit command arguments
and environment values. Runtime stdout and stderr are discarded by default.
With `--raw-log`, up to the first 1 MiB of merged output is retained
separately. Raw output may contain secrets. The most recent 20 diagnostic
sets are retained. Upstream components may maintain their own logs and
caches outside this retention policy.

The CLI propagates the backend exit code, maps signal exits to 128 plus the
signal number, and uses 130 for cancellation. History records a completed
zero exit from the supervised backend. A zero exit is not proof that a
Windows application opened a window.

## Validation status

Tests use synthetic Proton installation trees, fake UMU and Proton
executables, temporary prefixes, and real supervised Linux subprocesses.
No real Windows application, Proton runtime, or UMU runtime was executed
during development validation. The Arch commands above are for controlled
verification on the maintainer's system.
