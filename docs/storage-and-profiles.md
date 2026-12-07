# Settings, profiles, and recent applications

Phase 2 provides typed Python APIs for settings, profiles, recent applications,
and prefix policy. Callers create `Locations`, then pass its document paths to
`Configuration`, `Profiles`, and `Recent`. The current executable command
exposes version, help, and a [development launch workflow](development-launch.md).
A graphical interface and interactive profile commands are pending.

## Directory layout

Every application root is the listed XDG base plus `protonrun`. Unset, empty,
relative, and NUL-containing environment values fall back to the standard
home-relative base. Resolving locations leaves the filesystem untouched.

| Variable | Default base | Paths under `protonrun` |
|---|---|---|
| `XDG_CONFIG_HOME` | `~/.config` | `settings.json`, `profiles.json` |
| `XDG_STATE_HOME` | `~/.local/state` | `recent.json`, `logs/` |
| `XDG_DATA_HOME` | `~/.local/share` | Managed `proton/`, `graphics/`, and `prefixes/` |
| `XDG_CACHE_HOME` | `~/.cache` | `downloads/` and temporary cache data |

The managed Proton directory is separate from the
[existing installation search root](existing-installations.md).
Storage creates its application directory when a write, migration, or
recovery needs a lock. Log, download, component, and prefix paths are
reserved for the workflows that will use them.

## JSON documents

Each file is UTF-8 JSON with a `schema_version` integer and a `data` object.
Schema 1 uses the following payloads. Omitting the named payload member
is equivalent to an empty collection or factory defaults. Unknown keys,
duplicate keys, invalid types, and unsupported versions are rejected.
A missing file loads as empty storage and leaves the filesystem untouched.

| File | Payload |
|---|---|
| `settings.json` | `defaults` is a launch options object applied to factory defaults. Optional `proton_search_paths` lists extra absolute discovery roots. |
| `profiles.json` | `profiles` maps canonical absolute executable paths to records containing `executable` and `options`. The key must match `executable.path`. |
| `recent.json` | `entries` lists unique executable records, newest first. |

Each executable record contains absolute string fields `path` and
`selected_path`. Options are sparse. Omitting a field inherits the
preceding layer.

| Option | Value |
|---|---|
| `backend` | `umu` or `direct` |
| `proton_version` | Nonempty version identifier or `null` for automatic selection |
| `prefix` | Object with `mode`, `owner`, and applicable path fields |
| `arguments` | Array of strings, including empty arguments |
| `working_directory` | Normalized absolute path or `null` for no explicit directory |
| `environment` | Object mapping ASCII variable names to string values |
| `capture_logs` | Boolean |
| `graphics` | Schema 2 object of sparse [graphics options](development-graphics.md#settings-and-upstream-contracts) |

A prefix object uses `shared`, `custom`, or `isolated` for `mode`,
and `managed` or `external` for `owner`. Optional
`compatibility_root` and `wine_prefix` are normalized absolute paths.
Settings and profiles without graphics load with upstream graphics
defaults. Reading schema 1 leaves the file untouched. A save containing
graphics writes schema 2 atomically; later edits preserve that revision.
[Advanced graphics controls](advanced-graphics.md) use the same schema.
Each graphics key inherits independently. Explicit `auto` clears an
inherited value and delegates to upstream. The factory DXVK HUD preset is Off.
Disabled providers and non-custom presets retain their inactive child keys
in storage, so re-enabling a provider or returning to Custom restores them.
Recent history still uses schema 1. The schema 0 backup and recovery
workflow remains available.

## Identity and effective settings

Resolve a selection against the caller's base directory or the current
working directory. Resolve symbolic links for identity and preserve the
absolute selected spelling for display. Missing paths retain a canonical
identity from the resolvable components, so a dangling link can still
refer to the old target. Symlink loops are rejected consistently across
supported Python versions. Permission and other filesystem errors propagate,
including if they arise while resolving a missing path. Hard links with
different paths remain distinct. A renamed or relocated file has a new
identity. The old profile stays available by its original path and reports
the executable as missing. This enables user-directed recovery without
scanning the filesystem or guessing a new location.

`LaunchRequest.effective` applies factory or configured defaults, then the
saved profile for that executable, then explicit invocation overrides.
An empty arguments array or environment object replaces the inherited
collection. An empty environment value is a literal empty string.
`false` overrides `true`, and a present `null` explicitly clears the
directory or requests automatic Proton selection. A saved version
identifier remains intact when unavailable. The caller can check it
against known versions before launching.

Arguments remain individual strings. Environment names match
`[A-Za-z_][A-Za-z0-9_]*`. Arguments and environment values reject NUL.
Diagnostics and model representations omit argument contents and environment
values. Configuration files store environment values as plaintext, so
protect their contents and any migration backups.

Reset saves an empty profile that inherits current defaults. Remove deletes
the profile record alone, preserving the executable, prefix, saves, and
recent history. Recent history updates only through `Recent.record_success`
after a caller reports a successful launch. Recording an entry moves it
to the front under the document lock. History retains the latest 20
distinct identities, including missing targets. It supports individual
removal and clearing.

## Prefix policy

The default request is a managed shared prefix at
`$XDG_DATA_HOME/protonrun/prefixes/shared` with the Wine prefix in
`pfx/`. Isolated policies derive a stable directory below
`prefixes/isolated/` from the canonical executable path. Custom and
external policies require an explicit compatibility root, Wine prefix,
or both. Shared policies can also select explicit locations. An external
selection records requested ownership and location without adopting or
changing the prefix. The stored `owner` is a request. Resolving a policy
only produces `PrefixPaths`, even when the path already exists under
ProtonRun's managed directory.

Treat an existing location as unverified until the filesystem ownership
checks match its current paths, identities, marker, and authenticated
record. `PrefixAdoptionAuthorization` is the domain contract for explicit
approval tied to specific locations. The development launcher scopes
approval tokens further to an operation and observed state. See
[ownership, compatibility, and leases](development-launch.md#ownership-compatibility-and-leases)
for the implemented workflow and its limits.

## Writes, migration, and recovery

Writers take an advisory Linux file lock per document across the full
read, validation, and update. They write a private temporary file in the
same directory, sync it, replace the destination atomically, and sync
the parent directory. Readers see a complete old or new snapshot.
New documents, locks, and backups use owner-only read and write permissions.
When opened, existing documents, lock files, migration backups, and damaged
copies must be regular files owned by the effective user with no access for
group or others, execute bits, or special mode bits. Unsafe files raise a
permission error and retain their original bytes, ownership, and mode.
An operator can review and repair the named storage paths explicitly.
ProtonRun does not perform that repair. Final document and parent-directory
symlinks are rejected. The immediate storage directory must be owned by the
effective user and must not be writable by group or others. Ancestors above
that directory are assumed trustworthy. Use a user-controlled XDG root on a
filesystem with working locks and atomic rename.

Use `Configuration.update` or `Profiles.update` for a partial edit. The
callback receives the latest settings or profile while the lock is held.
It should change only the intended fields and can reject a same-field
conflict by comparing against the earlier value. Keep callbacks short and
avoid re-entering the same document. `save` intentionally replaces all
settings or the complete selected profile. Passing a stale snapshot to
`save` discards later edits to that document or record by design.
Cooperating processes must use the same document path and lock.

The storage layer validates both the existing document and each candidate
with the same schema and domain codecs. Validation failures preserve the
previous document.

Schema 0 is the flat form of the same payload with a top-level
`schema_version` of 0. Reads validate it without writing. Explicit
`migrate()` or the next successful update first preserves the original
bytes in a sibling `.v0.bak`, then publishes schema 1. A conflicting
backup stops the update. Future versions and corrupt documents are
preserved. `recover()` restores a valid legacy backup when the current
document is missing or malformed. If damaged bytes exist, recovery saves
them in a sibling `.damaged` file before writing. A valid or future
document, a corrupt backup, or a conflicting recovery copy stops recovery.

A failure before replacement preserves the previous document. If the
replacement succeeds and directory sync fails, the operation reports a
visible replacement with uncertain crash durability. Re-read the current
document before deciding whether to retry.
