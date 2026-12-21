## Install on an ARM64 Android device

Keep a private, known-good export of your world outside the app before trying this beta. Install **trasc-server-android-beta-0.13.0.apk** over the official signed 0.12.0 beta. Keep TRASC installed throughout the upgrade. If Android reports a signature conflict, stop and check the installed edition. Uninstalling can erase your local worlds.

Installing the APK leaves world updates under your control. You can continue playing offline.

## Update an existing Triptych Custom world

Exit the game on every connected client. Select the stock Custom / RoF2 world and open **Manage → Updates & builds → Update world**. Leave the Thor powered during the first update. It may download the reviewed source and compile the server on the device. Allow space for a full recovery copy, the build and temporary files.

- The launcher targets [Triptych ae16ef07](https://github.com/Russianranger/Triptych-Triumvirate/commit/ae16ef07c06e1586ada1188114f30c2a1a9b6773). It checks offline bot support and the second-screen inventory Move adapter, saves a verified recovery point, updates the world, tests zone startup and stops the test server. Use **Play** when ready.
- **Update details** lists eight SQL repairs and their results. It distinguishes repairs included in the build from changes observed during migration and data that was already correct. It reports the 44 NMS client files separately from the DLL and generated client data.
- The Android server build corrects the bot checks for migrations 9037–9039. A versioned database can receive a missing lookup index without resetting its version or replaying historical table drops.
- Conflicting required files or uncertain installation history can stop the update. Review the reported issue in **Troubleshooting**. Other profiles retain their existing tools.

## Recovery

After an interruption, reopen the runtime and let it finish any pending recovery. **Restore previous world** saves and verifies current progress before switching back. Keep both checkpoints until you have verified your characters and bots. Recovery copies can use substantial storage.

Single Profile Backup now streams to the selected file. New exports require 0.13.0 or later to restore. Older backups remain readable. Keep backups private because they include account data.

## What passed

- The [launcher tests](https://github.com/Russianranger/trasc-server-android/actions/runs/50848039368) cover the Android 13 debug upgrade, WebView and controller focus, native adapters, browser flows and backend checks. The signed release APK has the same certificate and package name as 0.12.0.
- In the [offline ARM64 rehearsal](https://github.com/Russianranger/trasc-server-android/actions/runs/50847347207), the updater built Triptych, created and verified the missing bot name index on an already-versioned world, checked 44 NMS files, registered a zone and repeated without a second build. Restore returned the test character from level 36 to 35. Restoring the safety copy recovered level 36. Both bots survived. The fixture used a synthetic client executable.
- On the [ARM64 cold build](https://github.com/Russianranger/trasc-server-android/actions/runs/50848039284), five repair checks found matching target data with no outstanding differences. Three found no matching rows in the seed. The report identifies those separately. Results depend on the contents of each world.
- Host tests restored a 200,211-entry single-profile archive and a ZIP64 payload over 4 GiB. A separate interrupted activation recovered and verified 200,210 entries.

## Device checks

This beta still needs a physical AYN Thor trial. Check login, bot summoning, second-screen Move and swap, the 1,440-slot client and your Android storage provider on a disposable world first. See the [update and recovery guide](https://github.com/Russianranger/trasc-server-android/blob/v0.13.0-beta/docs/update-world.md) for details.
