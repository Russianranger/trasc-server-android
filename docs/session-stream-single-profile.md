# Streaming Single Profile Backups

0.6.32 moved All Profile Backup to the streaming format because the legacy
per-file index stopped at 200,000 entries (see `session-stream-0632.md`). The
Single Profile Backup writer was left on that legacy format (`trasc-session-1`).
A single world with more than 200,000 files, folders and links therefore failed
in preflight with "Session contains too many files", while an All Profile
Backup of the same data succeeded. On small Java heaps the legacy writer could
also refuse earlier: "Backup file metadata exceeds this device's memory budget".

## Format

`SessionArchive.create` now writes `trasc-session-3` through
`StreamSessionArchive.createSingle`. It uses the same writer as
`trasc-all-sessions-3`: a ZIP with exactly `session-stream.bin` and
`session.properties`, bounded binary records, a SHA256 per file, and the whole
payload SHA256 and totals in the manifest. The bounds are the same: 2,000,000
records, 256 GiB of file contents and 512 MiB of record metadata.

The record names are the bare component names that format 1 used (`runtime/…`,
`database/…`, `binaries/current/…`, `configuration/settings.json`). They are not
the `worlds/<id>/…` names of the all-profile format. Sources are ordered runtime,
then `server`, then the other components, so `server/` exists before
`server/bin` and `server/logs` stream in. A single-profile stream refuses
`worlds/` and `global/` names, a runtime root that is not a directory, and
settings that are not a regular file. After the payload verifies, restore
applies format 1's completeness rule (`rootfs/etc/trasc-runtime.json` and
`work/settings.json`) and creates fresh `run/`, `incoming/` and `exports/`.

`SessionArchive.restore` dispatches on the manifest format. `RestorePlan`
accepts `trasc-session-1` and `trasc-session-3` for Single Profile Restore.
`allProfiles()` is unchanged, so a single-profile stream never routes to All
Profile Restore. The format-1 writer remains as `createLegacy` for compatibility
fixtures, and existing format-1 ZIPs keep restoring through the legacy reader.

Compatibility: new Single Profile Backups need a TRASC release newer than
0.12.0-beta to restore. Older releases refuse them before changing anything.

## Direct destination

Single Profile Backup now works like All Profile Backup. The launcher opens the
Android document picker first (`pick` kind `session-export`). `MainActivity`
reserves the transfer, opens the document and calls
`RuntimeManager.backupSession(OutputStream)`. The ZIP streams straight into the
document, and no copy is written to `work/exports/`. Progress and Cancel use the
activity panel. A cancel or failure deletes the incomplete document where the
provider allows it, and Cancel now reports a cancellation rather than a failure.
The bridge command `session_backup` still writes a local ZIP to `exports/` for
callers that need one.

## Old compiler caches

The backend keeps every incompatible compiler cache by design
(`source_updates.ensure_cache`). It records the cache in use in a pointer receipt:
`builds/custom-cache.json` for Custom and `builds/takp-cache.json` for TAKP. Each
client DLL compile also creates a `builds/client-dll-<timestamp>-<hex>` folder
that nothing removes. All of these travel in every backup.

**Backups & files → Free up storage → Old compiler caches** opens `builds/` in
the cleanup browser. `StorageFiles` allows deleting:

- `current` / `current-<12 hex>` folders other than the one the Custom pointer names;
- `takp-<12 hex>[-<12 hex>]` folders other than the one the TAKP pointer names;
- `client-dll-<timestamp>-<8 hex>` folders, except the ones named by
  `source_manifest` in `builds/client-dll-staged/build.json` or
  `logs/client-dll-deploy.json`.

If a pointer is missing or unreadable, every cache in that family stays
protected. If a DLL receipt exists but cannot be read, every per-compile folder
stays protected. Neither case blocks other cleanup. The staged DLL, Traditional
objects, matched releases, pointer receipts and other `builds/` files stay
protected. The pointers and receipts feed the cleanup signature, so a change
after review invalidates the deletion token.

## Qualification

- `SingleStreamSessionHostTest` covers:
  - round-trip of DB, binaries inside `server/`, logs, quests, the template
    database, links, broken links, a read-only directory and exclusions;
  - identical staged trees from the streaming and format-1 restores;
  - streaming to a destination with no private copy;
  - cancel and provider-failure cleanup;
  - corruption and injected ZIP members;
  - eleven crafted refusals.
- `--large` runs a 200,001-file world at a 48 MiB heap. The format-1 writer refuses it.
- `StorageFilesTest` covers cache pointers, DLL receipts, unreadable records,
  token invalidation and deletion.
- `ManagementHostTest` keeps its format-1 attack fixtures on `createLegacy`.
- UI tests cover the destination-first single export and the new cleanup shortcut.
