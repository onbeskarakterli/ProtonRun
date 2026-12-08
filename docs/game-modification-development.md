# Game file modification development

Phase 5A provides an internal Python API for authorized game file operations.
It has no provider, CLI command, GUI, or ordinary-launch integration. Use
synthetic or otherwise verified local content when developing against this API.

## Preview and approval

The `protonrun.modifications.transactions` module exposes
`preview_install`, `preview_rollback`, and `preview_recovery`. A preview
describes the game directory, provider/version, relative file paths, and
before/after file identities. It creates no files. Display those details to
the user and pass the exact plan's `approval` to the corresponding
`install`, `rollback`, or `recover` call only after explicit approval.
The fingerprint binds the operation to the identities in the plan and the
current ownership revision. It is a stale-plan check, not an authentication
secret. The caller is responsible for collecting explicit approval.

An install accepts immutable `Payload` objects with an expected SHA-256
digest and file mode. Existing unowned files are refused unless the
specific payload permits replacement and the user approves that plan.
Another provider's ownership or a changed owned file blocks replacement.
Updates preserve the first original for a later provider rollback. Rollback
restores original content, mode, and modification time or removes files
the provider created. File identities record SHA-256, size, mode, and
modification time. Each ownership entry also records provider and version.

Pass an existing private, user-owned state directory outside the game tree.
Use a single configured state directory for a ProtonRun installation and
a consistent game root for all providers. The state and destination files
must share a filesystem that supports Linux `renameat2`. The game root and
the edited files' parent directories must be user-owned and protected from
group and other writes. Destination parent directories must already exist.
The current API accepts regular, single-link files with no extended
attributes and a group matching the effective group. It preserves no access
times or filesystem-specific metadata beyond the recorded fields.

## Transaction and recovery

The engine reuses the shared Linux locking, private-file access, durable
replacement, and directory-sync primitives. It locks the root directory
inode for an entire mutation. It traverses directories with no-follow
descriptors and checks the live identity immediately before writing.
Original and replacement bytes are stored as verified blobs in private
state. A durable journal precedes game changes. Each file is published
atomically on the same filesystem. The ownership manifest commits only
after the entire operation succeeds.

Exclusive publication rejects a concurrently created target. Exchange for
replacement, and moving a file into private staging for removal, retain
the actual displaced file until its identity is checked. If a writer won a
race after the final identity check, unexpected bytes are retained in
private staging and the journal stays pending. Review the staged file and
current target before manual reconciliation. Cooperating ProtonRun
operations share the lock. External tools and running games can ignore it,
so close them before approving a modification. The engine does not provide
whole-directory atomicity or protect against arbitrary same-user changes to
the private state or directory topology.

On an ordinary failure the engine attempts to reverse completed
changes. After interruption, new operations are blocked until explicit
recovery approval. Recovery checks the journal and existing files,
preserves externally changed content, and leaves conflicts pending.
Ownership records and backup blobs stay in private state. Plan details
contain the game path for user review. Operation results contain the action
and file count. Errors may identify an affected relative file and omit
file contents and environment values.

## Local archive boundary

`protonrun.modifications.archive.read_zip` verifies the supplied bytes
against the expected archive SHA-256, preflights entries, and returns only
explicitly requested files in memory. It rejects unsafe names, conflicts,
links, encrypted or special entries, and oversized content. No archive
entry is extracted to disk by this helper. Current limits are 64 archive
entries or payload files, 64 MiB per file, and 256 MiB total. Future providers
must establish trusted provenance and any required signatures before using
these bytes to construct an approved game-file plan.

HTTP acquisition and resumption, non-ZIP archives, provider integrations,
blob retention policy, and launch-time coordination are separate work.
Phase 5A adds no runtime dependency and contains no third-party payloads.
[Component safety requirements](architecture.md#component-and-user-data-safety)
