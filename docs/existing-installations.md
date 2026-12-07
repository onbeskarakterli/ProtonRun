# Existing installations

Search configured roots and `$XDG_DATA_HOME/proton` in a deterministic order.
Use the XDG default of `$HOME/.local/share` when the variable is unset, empty,
or invalid. Inventory candidates read-only and resolve aliases so the same
installation appears once. Inspect executable and build layout compatibility
per backend and keep external installations outside the managed update and
removal lifecycle. Existing Steam-style compatibility tool roots may also be
added to discovery without requiring Steam. [XDG Base Directory Specification](https://specifications.freedesktop.org/basedir-spec/latest/)

| Maintainer example | Meaning |
|---|---|
| `~/.local/share/proton/` | Proton installation search root |
| `~/Games/ProtonRun/` | Direct Proton compatibility data root |
| `~/Games/ProtonRun/pfx/` | Wine prefix inside that root |
| `protonrun` | Existing executable command that may resolve to a user script |

Resolve these locations from XDG defaults, explicit selections, and the
existing environment. Keep the example paths out of application defaults.

## Prefix adoption

Show the resolved compatibility root and Wine prefix independently. Pass the
parent compatibility root to direct Proton as `STEAM_COMPAT_DATA_PATH`.
For UMU 1.4.4, use the existing compatibility root as the candidate
`WINEPREFIX` when it contains a real nested `pfx` directory. That release's
setup uses the nested directory for Wine data and sets Proton's compatibility
root to the supplied path. A standalone Wine-style prefix instead becomes a
candidate `WINEPREFIX` directly, with UMU managing a self-link. Existing
`pfx` symlinks require special review because setup may replace them. Check
ownership, existing links, prefix version metadata, and permissions without
writing. Offer an opt-in test using a verified copy if the layout or transition
is uncertain. A change to the original requires explicit authorization and a
recoverable backup. First launch itself can update the prefix. [UMU source](https://github.com/Open-Wine-Components/umu-launcher/blob/1.4.4/umu/umu_run.py) · [Valve Proton source](https://github.com/ValveSoftware/Proton/blob/proton_10.0/proton)

## Command coexistence

Inspect shell resolution with `command -v protonrun` or `type -a protonrun`
before suggesting a command migration. Preserve user-owned executables,
aliases, wrappers, and completion files. Detect target-file collisions and
PATH shadowing. Allow the desktop entry to invoke a package-owned entry point
explicitly, and offer an alternate command or explicit path where both tools
must coexist. Let users opt in to switching their shell workflow. Preserve
argument boundaries and working directory semantics, and validate existing
wrapper flags against representative invocations before claiming compatibility.
The existing script's contents and CLI contract are pending maintainer review.

Phase 2 stores prefix selections as requests. Existing directories remain
unverified until a filesystem ownership check establishes their status.
See [prefix policy](storage-and-profiles.md#prefix-policy) for the separation
between requested ownership, verified evidence, and adoption authorization.
