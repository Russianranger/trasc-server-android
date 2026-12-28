# Build Initial World

On the 0.15.0 beta, choose an empty built-in world and open **Manage → Setup → New setup**. This installs one independent world at a time. Use **Restore a backup** for a complete TRASC backup. For a populated profile use **Use existing files** or **Update World**. Named worlds retain their template workflows.

| World | Your input | TRASC prepares |
| --- | --- | --- |
| Triptych Custom | Supported Rain of Fear II client | Triptych server, December 22, 2026 database, checked SQL repairs, offline bots, inventory Move, maps, quests, plugins, Lua, opcodes, NMS files, dinput8.dll and regenerated client data |
| Traditional EQEmu | Separate, clean Rain of Fear II client | EQEmu server, five-part PEQ database, compatible quests, scripts, maps, server assets, opcodes and regenerated client data |
| TAKP | Windows TAKP 2.1 or 2.2 and a local login you choose | TAKP server, bundled database, eleven playerbot migrations, local account, TAKP maps and scripts, client helpers and generated files |

## Start a world

1. Choose **Choose game folder** for the directory containing `eqgame.exe`, or **Choose client ZIP** for an archive containing one complete client. Include the zone and model files. TAKP also needs `eqmac.exe`, the Windows DLLs and string and spell files.
2. To use a microSD card, open the side menu in Android’s file picker, select the card, then choose the game folder or local ZIP. Grant read access to the selected source. TRASC copies the game directly into private internal storage and leaves the original unchanged. The card can be removed once copying finishes. A cloud provider that streams a non-seekable ZIP cannot supply this type of input.
3. Check the internal space estimate. It reserves two uncompressed client copies for the playable installation and first recovery point, plus 14 GiB for Custom or 10 GiB for the other worlds. These are starting estimates. The installer checks available space again as the world grows.
4. For Custom, leave **Compile dinput8.dll on this device** selected to use Microsoft build tools in the dedicated Wine compiler environment. The first toolchain download needs explicit acceptance of Microsoft’s license. Clear the checkbox for the verified compatible package. TRASC checks the NMS files separately in both cases.
5. For TAKP, choose a local name and password of 1–19 characters each. Names accept ASCII letters, numbers and underscores. Passwords accept printable ASCII without spaces. If interrupted before account creation, enter them again.
6. Tap **Build Initial World**. Keep the launcher open, online and connected to power. TRASC prepares the runtimes and DirectX helpers, compiles the server or reuses matching output, imports the database, integrates the client and tests a clean start and shutdown. It reads back the first recovery point before enabling Play.

Open **Play** for the first game login. After setup the client and world run locally. In **Manage → Updates & builds**, expand the report for component results and use **Restore previous world** for a verified checkpoint. The first checkpoint covers the new local world and its client. The shared runtime, maps and the original external source are outside this checkpoint. Keep a separate exported profile backup for migration or device loss.

## If setup stops

- Reselect the source if the file copy was interrupted. If it finished, tap **Resume build** in the same world. A completed installation with an interrupted first backup retries recovery verification without recompiling or reimporting SQL.
- If the installer reports a changed source or database, preserve the files and review Logs. Avoid deleting the profile to retry a failed check.
- For a compiler failure, review `client-compiler.log`. Resume to retry, or clear the compiler checkbox while waiting for the DLL to use the compatible package.
- **Troubleshoot or set up manually** exposes the original tools. Manual changes are restricted while the installation owns the profile. Use the manual path from the outset for a separate database, different source revision or manual imports.
