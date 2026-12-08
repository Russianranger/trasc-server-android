## Opcode review and repair

Install the signed ARM64 APK over 0.8.1. Keep your installed app and data. This launcher update needs no server rebuild or database reimport.

Open **Manage → Setup → Opcodes** and select **Check opcodes**. If the local runtime is closed, choose **Open runtime & check**. Play and Updates also link directly to the file review.

- Triptych includes a second `patch_SoD.conf` for the EQExtractor2 developer tool. TRASC now checks the server copy in `utils/patches` and shows the ignored copy separately. Leave both source files in place.
- If all files match, the duplicate warning clears without replacing anything. Older combined warnings automatically get a separate quest and plugin check.
- For a missing or different Triptych file, stop the game and server in **Controls**, select only the affected file, and confirm **Repair selected**. TRASC backs up the original and checks the result. **Restore last backup** undoes the latest repair when the files and configuration still match that repair.
- Traditional and TAKP show their own comparisons and link to their existing server tools. Opcode repairs leave maps, quests, database tables and client files alone.

[Automated checks](https://github.com/Russianranger/trasc-server-android/actions/runs/47991273492) cover setup upgrades, file selection, backup and recovery, browser navigation, and the launcher on an Android 13 emulator. A separate test with the pinned Triptych files verified detection, repair and undo of the EQExtractor2 mismatch. Physical handheld testing is pending.

APK SHA-256

`9e73170ac9c7753bb9770ffb7374332d06f27da0b63f3f66211241f51d042f39`
