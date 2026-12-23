# Update world on TRASC Custom with RoF2

TRASC 0.13.4-beta targets [Triptych b527d055](https://github.com/Russianranger/Triptych-Triumvirate/commit/b527d055896428979641ab3d8a36b3d167af0278), the December 22 revision of Russianranger/Triptych-Triumvirate on main. **Update world** pins this revision for the entire job. A later push to main cannot change a download, retry or installed game. The stock Custom profile with RoF2 supports this path. Other profiles keep their existing tools.

## Upgrading from 0.13.1 through 0.13.3

Install the signed APK over your existing app. Your older world stays playable offline using its recorded server, client, database identity and repair checks. Open **Updates & builds** to see the installed and target revisions. The launcher version alone cannot tell you which world is installed.

| Installed world | Before updating | What changes |
| --- | --- | --- |
| Previous matched package, `8dd1cd0c` | Uses the original matched package | Full world upgrade |
| `ae16ef07` | 8 SQL checks | Includes both pet fixes, five global quest scripts and all newer content and server fixes |
| `715176a9` | 20 SQL checks | Rechecks the existing pets, scripts and client files. Adds the new task repair and rebuilds the server for F154–F158 |
| `b527d055` | 21 SQL checks | A verified installation can be checked again offline without another download, build or checkpoint |

Before updating on the Thor, export **Single Profile Backup** to separate storage and verify the export completed. The new-install database has no characters. Never import it over your game. Keep the device powered, allow about 1 GB for the source download and leave room for a full checkpoint and server build. **Manage storage** can clear superseded backups and build caches before you start.

The 21 repairs include regular pets and warders, temporary summons and pet AA ranks, armor, raid chests, tasks, spell vendors and crafting supplies. In **Update details**, compare the number checked by World with the individual repair results. **Database schema** shows separate outcomes for merchant stock, spell buckets and NPC walk speed. A customized layout retained by the server is flagged for review. F155 disables unused copies of tasks with unsupported rewards, while preserving any copies held by characters.

The new server can create its bot tables offline on a clean seed. A missing roster on a versioned or partially initialized database stops the update for recovery. The launcher checks both rosters and saved rules after migration and startup. Batch creation joins each bot save to the existing transaction. Normal online saves and bot deletion keep Triptych’s own transaction handling. The server also fixes simultaneous zone saves.

## Using the launcher

1. Exit the game on all connected clients. Open Updates and tap **Update world** once. The runtime can open automatically. If your server is running, the job saves zones and stops it before activation.
2. Keep the Thor powered and allow the job to finish. The first update can need a full ARM64 build to include the reviewed Move adapter and corrected bot checks. Open **Update details** for the repair results and individual NMS files. A second tap on an already verified installation rechecks the local deployment. It needs no network or rebuild.
3. After a successful startup check the test server is stopped. Use Play when ready. Use **Troubleshooting** only when more information or intervention is needed.

An unsupported source, unresolved migration, modified opcode, unrecognized DLL, missing generated-file baseline, locked required replacement, incomplete backup or space shortage can stop an update. Review the specific message. Do not reset database versions, replace a local file blindly or reinstall the old matched release to clear a warning.

**Restore previous world** shows the saved time and requests confirmation. A clean, verified snapshot of current progress is required first. Once restoration succeeds, the button points to the newer safety snapshot. If the runtime is closed, choose **View last update and backups** to access restore without starting another update.

The internal recovery point and the portable Single Profile Backup serve different purposes. Keep an independent known-good export before testing. New single-profile streaming exports need TRASC 0.13 or later. The legacy reader remains available. Restoring through a seekable Android document provider avoids copying the ZIP to the cache. A streaming provider needs temporary space for that copy as well as the unpacked data.

## Keeping storage under control

**Manage → Backups & files → World storage** is available in Custom even when the runtime is closed. There is also a shortcut beside **Update world**. Exit the client and choose **Scan storage**. If the server is open, the launcher offers to stop it first. Scanning is read-only for the world. The app total covers all profiles. The selection covers only this world, in decimal GB. Android accounting, shared blocks and sparse files can make the actual change differ from the estimate. The 60 GB target is advisory. Never clear Android app data to reach it.

The suggested cleanup selects old full checkpoints, temporary Update World build folders and unfinished deletions. A failed update can leave a full copy even after a successful rollback. Removing a temporary build can require a later download or compile. Review the dates and sizes, deselect anything to keep, then choose **Review deletion**, acknowledge the warning and confirm. Database and player saves start unchecked. Unrecognized folders, the live world, installed server, current source, client, settings and unrelated profiles are excluded. A new scan and an exclusive stopped-world check precede removal. Pending recovery blocks it.

**Future updates and restore point** offers two separate controls.

- Optional automatic cleanup defaults to off. After a verified update completes, it can remove the temporary build created by that job and the previous restore point it has replaced. It keeps the new verified copy, retained build retries and newer progress saved before a restore. It does not run after failures, restores or unresolved updates.
- Removing the current restore point has its own confirmation. This option needs matching successful update records and never joins bulk deletion. It disables **Restore previous world** until the next update that creates a new checkpoint. Save a portable backup outside TRASC first. A safety copy made during restore stays protected while it is current.

Run **Scan storage** again to check the result. The next log export includes the last measured category totals and cleanup time for diagnosis. The existing file browser can separately review imports, exports and old Wine prefixes. Archives copied outside the app remain where you saved them.

## What the update verifies

- A single worker resolves the commit and verifies the adapted source tree. The bot, ferry and inventory adapters must match. The server stage binds all eight executable hashes to the source inventory, compiler identity and adapter metadata. A qualified stage can be reused after interruption. The normal path does not follow a moving branch.
- A cold checkpoint covers the database, the entire server folder, the imported client, add-on locks, active source, managed inventory, configuration, setup state and deployment receipts. It is stored privately in the selected world. The maps link is recreated. Read-only maps, the Linux and Windows runtimes, unrelated backups, user imports and build caches are outside the replacement set.
- The checkpoint is streamed in deterministic order with SHA-256, mode, type, entry and length evidence. The saved copy is read back before live writes. The journal remains until activation or rollback has finished. If power is lost before activation, tap Update world to recheck the cached inputs. If it is lost during activation or restore, reopening the runtime first repeats rollback from the immutable point. A failed recovery blocks Play. Leave the files intact.
- Space requirements scale with the existing world. Allow room for a full extra copy, source and compiler staging, incoming files and a reserve. A manual restore also needs enough space to preserve current progress. Use **Manage storage** to review retained checkpoints and temporary builds.
- The file plan compares prior managed hashes, current files and the target. It preserves local and locked differences. Only unchanged, previously managed obsolete scripts can be retired. Conflicting required opcodes stop the job. The summary distinguishes 44 NMS overlay files from the DLL and four generated data files copied to two locations.
- The launcher can keep a verified local DLL, deploy a qualified stage or use the exact compatible DLL from the checksum-pinned package. The fallback imports only DLL and provenance data. It never installs that package's older server. A locally modified DLL needs review.
- The server's native migration command runs with the existing saved-rule protection. An included repair is present in the pinned source and generated verifier. **Applied and verified** requires a positive native changed-row count and a clean independent verification. **Already verified** means the checks were already clear. Missing target data and retained conflicts are reported separately. This cannot establish who originally changed a row.
- Bot manifest checks 9037, 9038 and 9039 use the corrected quote and condition fields. For an already versioned database, the only automated forward change is adding a demonstrably missing bot name index after backup. Historical group drops and the obsolete caster range are never replayed to repair a 9054 database. Unexpected SQL errors abort activation even with a successful process exit.
- The launcher checks roster keys, accounts, stored rule values, client data, offline bot helper, zone adapter, Setup results, local startup and dynamic zone registration. It requires a clean shutdown. The actual game client is not launched by this test.

## Evidence and troubleshooting

The selected world's private `backups/world-update` holds `active.json`, `last-verified.json`, `report.json`, `previous.json`, any outstanding `pending.json`, and the checkpoint directories. The activation record is shared by Setup, Updates and Play. A complete Custom profile restore creates a new database identity to invalidate pending bot actions. The first local Verify or Play checks the restored deployment, managed files, Move and bot helpers, and the saved revision’s SQL against the local database before accepting that identity. It never imports a replacement database. Database-only restores and player imports still require a fresh Update world. The deployed server retains pinned, read-only SQL probes so that gameplay checks do not require a compiler checkout or a network connection.

The Android log export includes the compact current and last verified reports when present. Check `world-migration.log`, `world-build.log`, `world.log` and the normal service logs for failures. The diagnostic export excludes checkpoint data and the large active inventory. A prior successful report is labeled separately when a later attempt stops.

## Reproducing validation

Run from the launcher checkout on a disposable host. The archive fixture accepts a local ZIP made with `git archive --format=zip --prefix=Triptych/ b527d055896428979641ab3d8a36b3d167af0278` in the Triptych repository. The optional MariaDB integration uses `mariadb-install-db` and `mariadbd` in bootstrap mode with fresh temporary directories. It needs no production database, socket, credentials or credentials file. Point `TRASC_DB_BASE` at the installed MariaDB prefix and add its bin and sbin directories to PATH. Use the reviewed server checkout and its matching tools directory. The full SQL fixture takes the uncompressed December 1 release snapshot and MariaDB 11.8 or newer.

```sh
export PYTHONPATH=backend:tests
export TRASC_TRIPTYCH_ZIP=/absolute/path/Triptych.zip
export TRASC_SERVER_SOURCE=/absolute/path/Triptych-Triumvirate/Release-NMS-Server
export TRASC_DB_BASE=/usr
export TRASC_RELEASE_SQL=/absolute/path/release-peq.sql
python3 -m unittest -v test_world_update test_world_archive test_world_mariadb test_world_bot_transactions
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/ui_world_update.cjs
TRASC_STREAM_HEAVY_TESTS=1 bash scripts/check-management.sh
python3 tests/world_checkpoint_stress.py
```

The UI test needs Playwright and Chromium. Heavy archive tests need a temporary filesystem with sufficient space and inodes. Allow at least 6 GiB and 1.3 million available inodes for the Java stress cases. Run the cold checkpoint stress case separately. It creates 200,001 files and does real disk synchronization. It can take several minutes.

The ARM64 rehearsal workflow uses the launcher at `a2e619e` when the branch commit message includes `[rehearse]`. Add `[from-0133]` to exercise `f1e504c` instead, or `[both-baselines]` to test both upgrades on separate runners. Both start with a disposable December 1 database. The runner imports a synthetic client, checks the actual zone and database offline, repeats the update, restores in both directions and exercises the native bot utility. A separate container uses the same World binary and another seed with no bot tables.

## Thor acceptance

1. Keep an independent profile export. Confirm your existing character, selected rules and offline Play before updating.
2. Run **Update world** and open **Update details**. Check `b527d055`, 21 repair results, both pet entries, the three schema results, NMS files, DLL, generated client data and zone startup. Review any preserved differences.
3. In Nektulos try spells 58, 165, 295, 315, 316, 317, 338, 443 and 3377. Check a Beastlord warder after zoning and after logging back in. Use Host of the Elements rank 7 on a target and confirm that the servants fight.
4. Stop the server, create a bot and summon it after Play. Move an item between bags with the second screen. Compare saved gameplay rules. Sell an item, let the zone close and return without restarting the server. A server restart can clear temporary stock by design.
5. Tap **Update world** again. It should report the local result without another build. On a disposable copy, verify both directions of restore and confirm Play still works without connectivity.
