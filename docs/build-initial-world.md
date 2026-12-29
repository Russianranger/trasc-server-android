# Build Initial World

On the 0.16.0 beta, choose an empty built-in world and open **Manage → Setup → New setup**. This installs one independent world at a time. Use **Restore a backup** for a complete TRASC backup. For a populated profile use **Use existing files** or **Update World**. Named worlds retain their template workflows.

| World | Your input | TRASC prepares |
| --- | --- | --- |
| Triptych Custom | Supported Rain of Fear II client | Triptych server, December 22, 2026 database, checked SQL repairs, offline bots, inventory Move, maps, quests, plugins, Lua, opcodes, NMS files, dinput8.dll and regenerated client data |
| Traditional EQEmu | Separate, clean Rain of Fear II client | EQEmu server, five-part PEQ database, compatible quests, scripts, maps, server assets, opcodes and regenerated client data |
| TAKP | Windows TAKP 2.1 or 2.2 and a local login you choose | TAKP server, bundled database, eleven playerbot migrations, local account, TAKP maps and scripts, client helpers and generated files |

## Start a world

1. Select **Link client folder · SD card**, **Import game folder** or **Import client ZIP**. Choose the extracted folder containing `eqgame.exe` for linking. TAKP also needs its matching `eqmac.exe`, DLLs, spell data and string files.
2. Linking on Android 11 and above requires the broad **All files access** permission. Choose a local game folder using the system picker. TRASC inventories the asset files and keeps working files in private storage. The other two options copy the client and work without this permission. You can remove the source after a private import.
3. Check the internal space estimate. It includes the working set and a recovery point plus 14 GiB for Custom or 10 GiB for the other worlds. Linked files need small local references. Available space is checked again as the world grows.
4. For Custom, leave **Compile dinput8.dll on this device** selected to use Microsoft build tools in the dedicated Wine compiler environment. The first toolchain download needs explicit acceptance of Microsoft’s license. Clear the checkbox for the verified compatible package. TRASC checks the NMS files separately in both cases.
5. For TAKP, choose a local name and password of 1–19 characters each. Names accept ASCII letters, numbers and underscores. Passwords accept printable ASCII without spaces. If interrupted before account creation, enter them again.
6. Tap **Build Initial World**. Keep the launcher open, online and connected to power. TRASC prepares the runtimes and DirectX helpers, compiles the server or reuses matching output, imports the database, integrates the client and tests a clean start and shutdown. It reads back the first recovery point before enabling Play.

Open **Play** for the first game login. After setup the client and world run locally. In **Manage → Updates & builds**, expand the report for component results and use **Restore previous world** for a verified checkpoint. The first checkpoint covers the new local world and its client. The shared runtime, maps and the original external source are outside this checkpoint. Keep a separate exported profile backup for migration or device loss.

## Move an existing client

Open **Manage → Updates & builds → Manage storage** with the game closed. **Export internal client** writes the current playable client into a new `TRASC-<world>-<id>` subfolder on the selected volume. The folder includes patched programs, installed DLLs, generated data, UI, settings and any private logs or screenshots. Keep it private. It excludes launcher receipts, Wine, characters and the server. Back up the world separately. A verified original RoF2 program is included alongside the patched Custom executable when available, to validate the patch on a fresh install. Keep modified exports specific to the world they came from.

After read-back, choose to use this folder immediately or select **Link existing folder** later. Run the game, log in and zone. Close it and choose **Reclaim internal copies**. This verifies the retained files and external assets before freeing space. Earlier checkpoints keep their original sizes. Before reclaiming, **Return to internal storage** works even without the card. Afterward it needs the matching SD assets and sufficient space. If a switch stops midway, return to internal storage and retry. After a cancelled or interrupted export remove only its named `.partial` folder.

Linked worlds require the card for offline play. Setup, restore and updates check external asset hashes. Play checks size, modification times and an in-guest read before launching Wine. Retain the external assets independently of world backups. **Relink client folder** verifies a moved or restored folder before switching. The original folder is never a profile cleanup target. **Export complete client** assembles a new snapshot of a linked world with its private edits.

## If setup stops

- Reselect the source if the file copy was interrupted. If it finished, tap **Resume build** in the same world. A completed installation with an interrupted first backup retries recovery verification without recompiling or reimporting SQL.
- If the installer reports a changed source or database, preserve the files and review Logs. Avoid deleting the profile to retry a failed check.
- For a compiler failure, review `client-compiler.log`. Resume to retry, or clear the compiler checkbox while waiting for the DLL to use the compatible package.
- **Troubleshoot or set up manually** exposes the original tools. Manual changes are restricted while the installation owns the profile. Use the manual path from the outset for a separate database, different source revision or manual imports.
