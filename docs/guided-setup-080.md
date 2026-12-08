# TRASC 0.8.2-beta · Guided setup

This is an Android launcher test build, version code 98. It uses the 0.7.3 release package identity and the same matched-release manifest and native components. It does not change the gameplay rules, add new bot types or require a server rebuild for a working world.

## Updating a working install

Install the signed APK over 0.8.1, 0.8.0 or 0.7.3. Keep the existing app and data installed. Open **Play** and check the selected world. Choose **Verify** if prompted. A check may open the local runtime and database. It reads the installed components and keeps your existing world in place. If the game or server is running, stop it in **Controls** before requesting a new installation check.

Play and Manage → Setup share the same verification results. A stopped runtime can show saved results. **Verify & play** checks them again before startup. **Play** waits for the login server, world and zone launcher before opening the game. **Return to game** reopens an existing client. A failed stage stops the sequence and offers a way to inspect the problem. The six manual start and stop controls remain under **Controls**. Choose **Settings → Launcher theme** to change the look.

## Reviewing opcodes

Open **Manage → Setup → Opcodes** or choose **Review opcodes** from a failed check. Select **Check opcodes** (or **Open runtime & check**). This comparison reads installed files without replacing anything. The first check after upgrading also separates older combined warnings from the quests and plugins result.

Triptych ships two different files named `patch_SoD.conf`. The server uses the copy in `utils/patches`. EQExtractor2 has its own copy for development. Leave both in place. Expand **Ignored copies & checksums** to see why a file was skipped.

If everything matches, no repair is needed. For a missing or different Triptych file, stop the game and server in **Controls**, select just the affected file and confirm **Repair selected**. TRASC saves the original and checks the result. **Restore last backup** undoes the latest repair if those files and the configuration are unchanged. If only a recorded checksum is available, review the matched package to recover the corresponding source. Traditional and TAKP use their existing server asset tools for changes.

## Starting a world

Previewing a world card does not switch profiles or import anything. Choose the action beneath it to continue. Each profile keeps its own progress, imported files and settings.

| World | You provide | TRASC prepares |
| --- | --- | --- |
| Triptych (TRASC Custom) | Complete RoF2 game ZIP and a full compatible Triptych SQL or SQL.GZ database, optionally inside a ZIP | Matched server, scripts, client add-on, maps and local game data |
| Traditional EQEmu | Separate clean RoF2 ZIP and a full PEQ database or complete five-part PEQ ZIP | Server source, quests, helpers, assets, maps and a build on the device |
| TAKP | Windows TAKP 2.1 or 2.2 game ZIP including eqmac.exe | Pinned database, world content and a build on the device. Create a local account when prompted. |

Use a game client you own. Internet is needed for downloads. Local play remains available offline after setup.

1. **Your files** shows the selected world's requirements. The picker checks ZIP contents locally before downloading services. Select **Install runtime & review** for the full checks on a new device. The space estimate covers client extraction. Allow more space for the server, build and database.
2. **Game services** shows the server runtime, client runtime and graphics helpers. Missing services appear in the review. Offline archives and individual installers are in the expandable tools.
3. **World & server** shows the planned imports, downloads and any required build. Review the task list before selecting **Install & verify**. **Pause after current task** lets the active task finish. When resuming, review the remaining work after the launcher checks the saved installation.
4. **Client & login** checks generated files and the local login address. Use the affected item's repair control and related log. If only generated files are stale, review the file refresh before applying it.
5. **Final checks** shows required results separately from actions you can only confirm in the game. Triptych has 12 required checks. Traditional can pass 11 of 11 required checks with compatibility still awaiting first login. Confirm world entry and companion summoning only after testing them in the game.

A reviewed task has not run yet. A completed operation may still need verification. **Activity & verification history** holds the latest events. Use **Manage → Updates & builds** for upstream comparisons.

## Restoring a backup

In **Manage → Setup → Restore a backup**, choose **Single Profile Restore** for the selected world or **All Profile Restore** for a multi-profile backup. A standalone SQL seed belongs in new setup. The native preview lists each profile's local data and runtime, including anything that stays untouched. You can cancel at this point. If data would be replaced, acknowledge that in the preview before confirming. A newer character or world state could be lost.

TRASC verifies the archive before activation and then checks the restored worlds. Reopen **Last restore results** in Setup or Backups & files to review individual outcomes. Results describe the time of restore. Verify the current world again before playing.

## Test coverage and device checks

The browser tests use the packaged HTML, CSS and scripts with a simulated Android bridge. Run the setup worker checks with `python -m unittest discover -s tests -p 'test_setup*.py'` and the archive, controller and native host checks with `bash scripts/check-management.sh`. The focused Playwright tests are `tests/ui_opcodes.cjs`, `tests/ui_first_visit.cjs`, `tests/ui_readiness.cjs`, `tests/ui_guided_play.cjs` and `tests/ui_restore_review.cjs`.

On a handheld, check an in-place upgrade first. Confirm the saved profile, enter a zone offline, summon an existing companion and return to the running game. For fresh setup, use an empty profile. Test cancellation before testing a real replacement with a disposable backup. Verify that each restored profile reports its own result after reopening the launcher.
