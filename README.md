# TRASC Server for Android

**[Download TRASC Android Beta 0.13.0 for ARM64](https://github.com/Russianranger/trasc-server-android/releases/download/v0.13.0-beta/trasc-server-android-beta-0.13.0.apk)** · [Release notes](https://github.com/Russianranger/trasc-server-android/releases/tag/v0.13.0-beta) · [Setup and upgrade guide](docs/guided-setup-080.md)

Install over the signed 0.12.0, 0.11.0, 0.10.0, 0.9.2, 0.9.1, 0.9.0, 0.8.2, 0.8.1, 0.8.0 or 0.7.3 beta to keep your profiles. Open **Play** to continue with the selected world. For a new installation, choose Triptych, Traditional or TAKP, then set up a world, check existing files or restore a backup. The launcher checks the files you select and shows a plan before importing your world.

**[Build Initial World](docs/build-initial-world.md)** is available in the 0.15.0 test build on this branch. In an empty Triptych Custom, Traditional EQEmu or TAKP profile, open **Manage → Setup → New setup**. Select a client folder or ZIP from the device or SD card. TRASC creates a private internal copy, builds and checks the world and verifies its first recovery point.

**[Update world](docs/update-world.md)** runs the Triptych Custom / RoF2 update from **Manage → Updates & builds**. Exit the client first. The launcher saves a verified recovery point before replacing world data. Open **Update details** to see SQL repairs, NMS files and the DLL separately. **Restore previous world** protects newer progress with a second checkpoint. Keep a separate, compatible full backup before trying this beta. New single-profile ZIPs require 0.13 or later to restore.

**Prepare an offline rebuild.** In **Setup → Offline runtime archive**, download and save the pinned runtime to your device or SD card. Import your server source and open **Manage → Updates & builds → Check readiness**. For Traditional, supply missing websocketpp headers with **Import websocketpp** or **Prepare dependencies online**. **Export prepared source** saves the source revision and its verified dependencies. Import that ZIP and the matching runtime archive on another device. Database, quests and maps are separate inputs for starting a new world. A complete session backup carries installed world data and characters.

**User guide** opens from the launcher header and from short links beside the relevant task or error. The guide is included in the APK. Close it or press Android Back to return to the same task. The new runtime archive and source tools can be used without rebuilding a working server.

**Add a named world** from the World profile switcher. Choose **Add world**, enter a name, select a server template and client, then create it. The switcher holds the three built-in worlds and up to three additional worlds. Each new world starts with its own setup, characters, database and client files. Two worlds can use the same template. Triptych-compatible and Traditional worlds can specify a compatible GitHub fork and revision under **Server source**. TAKP uses its pinned source.

**Template requirements.** A maintainer can declare checksummed dependencies, database, quests, maps, server assets and accepted client builds for a named world. Import a template in **Add world**, review its requirements, then fetch or import each file in **Setup → Template requirements**. [Player and maintainer guide](docs/world-templates.md) · [Download the Traditional PEQ example](https://github.com/Russianranger/trasc-server-android/releases/download/v0.13.0-beta/traditional-peq.json)

Select a world and choose **Export template** to share its setup choices. On another installation, **Add world → Import template file** fills in the form for review. Use a session backup to transfer the installed game data and characters. Setup or updates may need internet access. An installed local world can be played offline.

**Alternate clients.** A named Triptych-compatible or Traditional world can select Project Hailstone or The Outer Brood. For Hailstone, import the Windows x64 client and your compatible RoF2 game assets, then prepare the local connection. The Windows launch path is experimental. Linux ARM64 packages can be identified. The Outer Brood supports importing and inspecting its x64 build, with exact identification for the catalogued build 630 and separate reporting for matching date markers. Play requires a compatible ToB server and client runtime.

**[Second screen](docs/second-screen-090.md)** is optional. Open **Settings → Second screen** or the in-game gear menu to choose Classic StoneUI or Dark fantasy. Move and swap whole stacks from the bag grid, frame live quantity dialogs, switch between two hotbars and spell gems, or choose an animated class emblem for a Custom character. The in-game gear menu accepts an optional StoneUI artwork ZIP without changing the game skin. A separate, presentation-capable Android display is required.

**To enable Move** on a supported Triptych or Traditional world, stop the game and server, open **Manage → Updates & builds**, select **Build imported source**, then **Deploy successful build**. Start the game and choose **Inventory → Bags → Move**. Ordinary play and the other panels continue to work with your existing binaries.

**Manage → Setup → Opcodes** compares each installed patch and opcode file with its server source. If an earlier check flagged a duplicate `patch_SoD.conf`, choose **Check opcodes**. TRASC ignores the EQExtractor2 developer copy. Triptych can back up and repair selected differences. Matching files need no changes.

**Controls** contains the six manual start and stop buttons. For server restart, open **Manage → Server**. **Settings → Launcher theme** changes the artwork across all three worlds. Gameplay rules, native runtime components and the matched server package are unchanged in this launcher update.

[Previous beta 0.9.1](https://github.com/Russianranger/trasc-server-android/releases/tag/v0.9.1-beta) · [Stable 0.6.42](https://github.com/Russianranger/trasc-server-android/releases/tag/v0.6.42)

**Russianranger foreword;**

This app is vibe coded utilizing ChatGPT's Codex with Astra "Extra High" thinking model. As of the time of this foreword (9/18/26) I have been working on this for about 1 week. This app is a way for me to easily replicate what I was doing manually in Termux with server compilation/running and then running the client in Winlator/GameNative and tinkering with those settings. I just wanted an easier, and more intuitive way to pull the custom Triune fork (forked off Saltmontes5k fork) that had ascendant and other custom additions and integrate it into the server. This project turned out to be a lot more lucrative than just that. So what does this app do, and what was it meant for?

**This app allows you to do the following;**
- Pull my server fork which is geared for Arm64 architecture and has all the toolchains needed to compile a server on Android ARM
- Pull a map repository
- Import a database from the server repo
- Build the server *in the app*
- Backup/export server/database
- Deploy a server on the device
- Import your legally obtained ROF2 client *to play inside the app*
- Controller support with mapping layers (you can change mappings at the click of a button)
- Has an SQL editor to alter the database
- Has a GUI for all the server rules that you can change in the app

**What was it meant for?**
- A device running Android, with at least 8gb of RAM, and a Snapdragon 8 Gen 2 SOC
- I play this on my AYN Thor Max (16gb of RAM) with *no* issues in terms of FPS and stability* (*still have to stress test this more)
- Someone with a little bit of knowledge into the workings of server, its not idiot proof

Hopefully someone else out there, with the same niche interest as me can find value in this and enjoy it too.

**AI Description Below**

A standalone Android control app for [Russianranger/Triptych-Triumvirate](https://github.com/Russianranger/Triptych-Triumvirate), initially targeting the AYN Thor's ARM64 Android environment. The app owns its runtime, database, source, builds and server files. It does **not** require installing Termux, root, a PC-hosted server or a web service.

**Status: device testing preview.** On the AYN Thor, the user has confirmed compilation, database import and connection from the existing client. The user has also confirmed complete session backup/restore, controller bindings and client input on 0.2.1. On 0.3.4, the user confirms visible character models, animations and movement inside embedded ROF2. The 0.3.6 device pass confirms correct graphics using the Adreno 740 through VirGL; performance and loading remain poor. Version 0.3.7 improved repeat startup and asset loading on-device, but performance remains inadequate. Version 0.3.8 substantially improved loading on the Thor with verified PRoot acceleration, but world FPS is still poor. Version 0.3.9 added display-buffer reuse and separate Wine/display measurements; the first device comparison favors Single thread, but FPS remains poor. Version 0.3.10 adds an experimental native OpenGL worker alongside Single thread, records its activity and preserves both runs' startup logs for the next comparison. The 0.3.10 worker comparison did not improve performance and revealed game threads restricted to CPU 0. Version 0.4.0 adds Turnip/DXVK and a reversible available-core affinity option. Playable performance and zone-state restoration still require verification.

## Downloads and first setup

**App 0.6.20 / code 69 — Aligned runtime, server and client controls:** Seven launch buttons align in one row on landscape/wide screens and compact grouped rows on narrow phones across all worlds and themes, with stacked labels and visible Runtime, Server and Client groups. Stop client remains available while the server is busy. The latest Thor logs record all 156 Paineel NPC creations; the user also reports NPC dialogue and doors opening while models remain invisible. These observations do not establish delivery of NPC spawn packets to the client. NPC visibility remains unresolved. ARM64 server qualification passed bulk and individual NPC spawn encoding checks; it does not change the deployed server or renderer. The 0.6.19 camera adjustment and Spawns/Netcode diagnostics remain included; the camera rate has not yet been confirmed on-device. Install as an update and keep the existing client/database/server build. The original `spells_en.txt` remains separate from exported `spells_us.txt` and `SkillCaps.txt`. All 21 native components are reused from verified 0.6.19. All CI checks passed. [TAKP setup and testing guide](docs/takp-world-0616.md) · [Release verification](docs/release-status-0620.md).

**App 0.6.10 — Client UI activation:** Choose an installed skin for an existing character, optionally apply its matching window layout, and restore the previous settings from an exact backup. Both profiles include root-level `UIErrors.txt` in exported logs and label the client gear action **Return to Launcher**. [StoneUI device test](docs/client-ui-activation-0610.md).

**App 0.6.9 — Traditional client startup:** Short private temporary paths let Wine and PRoot create their sockets on Android. StoneUI ZIP imports also accept the skin's packaging manifest. Keep the installed runtimes, Wine prefix, imported client, DirectX helpers and compiled server. [Client retry steps](docs/client-startup-069.md).

**App 0.6.8 — Traditional deployment and quests helpers:** Deploy and start the verified Traditional build, validate its PEQ/local-login schema with database backups, and prepare/export matching RoF2 client files. Plugins and Lua modules are detected in the imported quests tree and share its revision; existing standalone imports remain fallbacks. Your successfully staged build can be deployed without recompilation. [Device test steps](docs/traditional-deploy-068.md).

**App 0.6.5 — Traditional ARM64 compilation:** Traditional now imports the pinned [Russianranger/Server](https://github.com/Russianranger/Server) source, applies a checked patch recipe in a separate build copy, and compiles/stages all nine server tools. It uses its own Debian Bookworm runtime and defaults to one compiler job. Version 0.6.8 adds the deployment and local-login path described above. [Setup guide](docs/traditional-profiles.md) · [Research and CMake recipe](docs/traditional-arm-build.md).

**Beta 0.6 — runtime installation repair:** expands hard links into regular files when installing server/client runtimes, avoiding the `link failed: EACCES` failure reported on Fold6/Android 16. Existing working installations need only the APK update. [Release and testing instructions](docs/beta-06-release.md).

**Independent world profiles:** switch between TRASC Custom, Traditional EQEmu and TAKP World. Each owns its runtimes, database, server and client files. All ten tabs cross over; Traditional has ten bundled 16-bit adventure scenes, quests/plugins/Lua/assets imports, split PEQ seed bundles and a clean-client baseline. [Traditional profile guide](docs/traditional-profiles.md) · [TAKP profile guide](docs/takp-world-0616.md).

**App 0.5.7 — Fixes and shared session controls:** the runtime panel includes server Start/Stop/Restart and separate server/client activity indicators on every tab. **Fixes** contains ferry management, retired-trial cleanup, Nektulos maps, spell compatibility and Wine prefix recovery. Each tab has a distinct offline fantasy illustration. Existing server binaries, client DLL and accepted ferry installation remain compatible. [Update and testing instructions](docs/preview-notes.md).

**Runtime 1.1 update:** fixes the missing `uuid/uuid.h` compilation error by including `uuid-dev`. Existing users can select **Setup → Shut down runtime → Download runtime**, then retry **Build imported source**. This preserves imported files and the build cache; no APK reinstall is needed. [Runtime update details](docs/runtime-release-notes.md).

- [Android preview release](https://github.com/Russianranger/trasc-server-android/releases/tag/preview): install the APK once the Android workflow succeeds.
- [ARM64 runtime release](https://github.com/Russianranger/trasc-server-android/releases/tag/runtime-v1): the app downloads this automatically, or you can transfer `runtime-arm64.tar.gz` for offline installation.
- [Traditional/TAKP ARM64 build runtime image](https://github.com/Russianranger/trasc-server-android/releases/tag/traditional-runtime-v1): Traditional and TAKP install independent copies of this compatible dependency image; offline archives must match the selected profile's installer.
- [Build status](https://github.com/Russianranger/trasc-server-android/actions).

1. Install the APK on an ARM64 Android device (Android 8/API 26 or newer; primary target Android 13 Thor).
2. Open **Setup → Install runtime**. Download it, or select the offline `.tar.gz`. Online downloads verify the release SHA-256 manifest. Offline archives should come from this project's runtime release.
3. **Import server**: the default link is your Triptych fork. Enter a branch, tag or commit and download it. Alternatively choose a complete source ZIP. Public GitHub repositories are supported; private repository authentication is not included in this preview.
4. **Import maps**: enter the actual maps repository/direct HTTPS archive link, or choose its ZIP. No maps are bundled. Archives can contain `base/`, `nav/`, `water/`, `legacy/`, a containing `maps/` directory, and one GitHub wrapper directory. Import the complete maps set before starting. Replaced files are copied to `backups/maps-before-import/`.
5. **Select database**: scan the imported files and choose the full seed. The scanner recognizes `.sql`, `.sql.gz` and SQL members of ZIP files, including `Release-NMS-Server/database/release-peq.zip`. Individual migrations are also visible: choose the **full database**, not one migration. Separate database file uploads use Android's file picker. Replacement requires the explicit replacement checkbox and backs up the old database first.
6. **Builds → Build imported source**. Start with two compiler jobs, connect power and inspect `operation.log`. Deploy the successful build. Builds happen locally and may take considerable time.
7. **Server → Start server**. The initial start creates a backup before upstream schema migrations. Export client data, then use the matching files in your existing modified ROF2/Winlator client.

Reserve at least **12 GB free**, with additional space for large map sets, SQL dumps, preserved source, staged binaries and backups. The app reports available storage and refuses archive entries that will not fit. Uninstalling or clearing app storage removes the local world: export important data first.

## Implemented management flows

The server build/start/export flows below describe the **Custom** adapter. Traditional uses its own verified compilation and deployment adapters; follow the profile guide for its schema, local-login, quests and clean-client setup. Physical Thor first login and zoning remain device acceptance.

| Area | Controls |
| --- | --- |
| Runtime | Online download or offline archive install, open, graceful shutdown, runtime log |
| Source | GitHub link + branch/tag/commit; offline ZIP; exact commit recorded; preserve previous source |
| Maps | GitHub/direct archive or offline ZIP; wrapper detection; backup replaced maps; reversible legacy Nektulos pair |
| Database | Select discovered seed; compressed import; SQL editor; consistent snapshot backup; export/restore |
| Gameplay | All rules in collapsible, searchable categories; source types/descriptions/defaults; field-specific validation; changed-values-only saves; dynamic worker count |
| Server | Start, stop, restart; process status; advertised login/world/UCS IPv4 address |
| Builds | Local CMake/Ninja compilation; staged deployment; previous binary rollback |
| Files | Browse, import, copy, move/rename and export, including individual Nektulos map corrections |
| Client data | Generate/export `spells_us.txt`, `dbstr_us.txt`, `SkillCaps.txt`, `BaseData.txt` as a ZIP |
| Diagnostics | Live command/process logs; export log bundle and sanitized management status |
| Complete sessions | Segmented ZIP with runtime, cold database + SQL snapshot, binaries, maps, logs, source, builds, settings, backups and client; restore before runtime installation |
| Client preparation | ZIP extraction with temporary-copy cleanup; DLL presence/hash; saved gamepad keyboard/mouse bindings and focused input diagnostic |

The gameplay GUI changes SQL rule values. Save settings, then restart so every process reads the same rules. Zone-specific rule overrides still apply. `Zone:StateSavingOnShutdown` gates both saving and loading in this fork; disabling it does not erase saved rows. `Character:RaidExpMultiplier` is a penalty fraction, and the final raid multiplier is separate. The UI preserves tiny values such as the fork's `1e-13` final raid multiplier.

Dynamic **zone worker processes** are configured using the `trasc` launcher and the worker count. Gameplay instances/dynamic-zone records are a separate database concept; the SQL workspace offers table discovery and queries for those records. Missing tables produce a real database error rather than fabricated settings.

## Runtime and storage design

The APK contains the Android Java interface and a pinned ARM64 Android build of PRoot and its loader. Android extracts these packaged executables into the APK's native library directory. A separately downloaded, app-owned Debian Bookworm ARM64 filesystem supplies MariaDB, Python, Git, CMake, Ninja, GCC and the server's development libraries. PRoot translates filesystem access so the glibc server and compiler run within that filesystem without root.

The foreground service and partial wake lock keep normal background imports/builds/server sessions active. Android/OEM force-stop, memory pressure, thermal behavior and filesystem execution restrictions still require device verification. This is a sideloaded preview; no Play Store distribution is claimed.

The WebView loads only APK assets through a blocked-by-default asset handler. It has no general network or filesystem access. A Java bridge talks to an authenticated loopback control daemon. MariaDB uses a separate local port, `13306`, and generated database credentials; the public server address never changes the database host. Credentials and API tokens stay in app-private files. Import only source and SQL you trust: builds run imported code and SQL imports intentionally execute the selected database dump.

The file manager shows paths relative to the private workspace:

```text
sources/current/       imported source + recorded revision
sources/previous/      source before the last update
builds/current/        CMake/Ninja build cache
server/bin/            deployed binaries
server/bin.staged/     successful build waiting for deployment
server/bin.previous/   binary rollback
server/quests/         editable live quests/plugins
maps/                  large map data, separate from source
database/              MariaDB data (use backup/restore)
incoming/              imported archives and files
backups/               database snapshots and map backups
exports/               generated client and log ZIPs
logs/                  runtime, build and process logs
```

Updating source does not overwrite the live quests or database. Copy selected new quest files into `server/quests/` using Files. Replacing a file is explicit: move the old file to a backup path, then copy in the replacement. Database migrations are not reversed by binary rollback; restore the matching database snapshot if necessary. Backups lock database tables while dumping to obtain a consistent snapshot, which can briefly pause gameplay.

The launcher in this fork has a short forced-shutdown path. The manager pauses its restart loop, signals its zone children and allows up to 90 seconds for them to save before shutting down the launcher, world and other processes. Timeout is logged. Test actual zone state survival on the Thor; app force-stop cannot guarantee a save.

## Build configuration

The local server build retains your Lua include/library paths:

```sh
cmake -S Release-NMS-Server -B /work/builds/current -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DEQEMU_BUILD_LOGIN=ON -DEQEMU_BUILD_SERVER=ON \
  -DEQEMU_BUILD_CLIENT_FILES=ON -DEQEMU_PREFER_LUA=ON \
  -DLUA_INCLUDE_DIR=/usr/include/lua5.1 \
  -DLUA_LIBRARY=/usr/lib/aarch64-linux-gnu/liblua5.1.so
```

These are **Debian ARM64 paths inside the app's runtime**, not Android NDK paths. Your server fork supplies `target_include_directories(lua_zone PRIVATE ${LUA_INCLUDE_DIR})`. The imported source must include its bundled dependencies and quests. Arbitrary upstream revisions can introduce incompatible dependencies; failed builds leave current binaries available.

To build the APK on Linux: install JDK 17, Gradle 8.11.1, Android SDK 35/build tools 35.0.0 and NDK 27.2.12479018, then:

```sh
export ANDROID_HOME=/path/to/android-sdk
bash scripts/build-proot.sh
python3 -m unittest discover -s tests -v
gradle :app:assembleDebug :app:lintDebug
```

Build the runtime on an ARM64 Docker host with `bash scripts/build-runtime.sh`. `tests/integration_runtime.py` checks real MariaDB import, rules, SQL and backup/restore inside that image. GitHub workflows build and publish both deliverables. Since 0.1.2, main builds explicitly select and cache the preview key before compiling; the pinned public certificate stops publication if that key is lost or changes. Release APKs use the permanent offline signing identity recorded in `docs/release-signing.json`. Release manifests identify each artifact's source commit, checksum and signing certificate, and preview tags follow the published builds.

## Tests and scope

See [device test sequence](docs/device-tests.md). Automated tests cover hostile archive paths, symlink rejection, size limits, nested database discovery, map replacement backups, preservation of runtime edits, rule validation, SQL restrictions and process cancellation. They do not replace physical Android testing.

The Client tab imports an owned ROF2 client and can launch it through the optional client runtime. Configurable AYN gamepad mappings, touch and physical keyboard/mouse reach the embedded display. Native DLL loading is reported only after Wine logs confirm it. ROF2 has reached the world with working models, animations and movement. The optional VirGL path forwards graphics to Android; device GPU behavior, playable performance and sound remain under development. See [client setup and tests](docs/client-runtime.md). No EverQuest client assets or maps are distributed in this repository.

See [third-party notices](THIRD_PARTY_NOTICES.md) for runtime component sources and licenses.

## Complete session backup and restore

Use **Single Profile Backup** for the selected world or **All Profile Backup** for every world. Choose an Android document destination first. The manager then stops the embedded client and game server processes, makes a SQL snapshot, stops MariaDB cleanly, closes the runtime and streams a ZIP64 archive straight to that destination with progress and Cancel. No second copy is written to `exports/`, and a cancelled or failed export deletes the partial document. The server stays stopped until you open the runtime and start it again.

Preview **0.2.1** fixes backup/restore of Debian multiarch filenames such as `binutils-common:arm64.conffiles`. If a backup fails after shutdown, its error is saved in `logs/app.log` and the runtime stays stopped. Open it again when ready to continue; no database reimport or server recompile is needed.

**Logs → Export log bundle** and the Server tab's log export work even with the runtime closed or unable to start. Log listing and viewing also run directly in Android. Bundles contain complete regular files from `logs/` and `server/logs/`, plus selected imported-client startup diagnostics (`dinput8.log`, `dbg.txt`, and `Logs/dbg.txt`, `dbg.log`, `UIErrors.txt`, `crash.log`, with case-insensitive selection) and native app/device/runtime status; the viewer shows the latest 64 KB per file. Symlinks, settings and API-token files are excluded. A fresh app with no logs can still export its native status. Save the ZIP with Android's document picker.

The ZIP has separate `runtime`, `database`, `binaries`, `maps`, `logs`, `server`, `sources`, `builds`, `backups`, `configuration` and `client` sections. It includes the active runtime and current/previous/staged binaries, live quests, physical database files, the SQL snapshot, source/build caches, Nektulos recovery files and controller profile. It excludes transient `incoming/`, `exports/`, `run/`, host temporary files and the previous session recovery directories. Both backups use the streaming format: one record stream plus a small manifest, with a SHA-256 hash per file and for the whole stream, permissions and symlinks (`trasc-session-3` for one world, `trasc-all-sessions-3` for all worlds). Older Single Profile Backups (`trasc-session-1`, with a per-file index) still restore. No client assets are distributed by the project.

On a new compatible ARM64 installation, choose **Setup → Choose complete session ZIP**. Runtime installation is unnecessary. To replace an existing session, enable the replacement checkbox. All files are extracted into a staging directory and verified before activation. The previous work/runtime directories remain as one recovery generation; the next successful restore replaces that generation. Interrupted activation rolls back at the next app launch. The original selected ZIP is untouched; its temporary app copy is deleted after the attempt.

Keep enough space for the imported ZIP, the full extracted session and the existing session. Backups support up to 256 GB unpacked and 2,000,000 entries (files, folders and links). The older single-profile format stopped at 200,000 entries; new Single Profile Backups require TRASC 0.13.0-beta or later to restore. Compiler caches under `builds/` travel with the backup, and the backend keeps an old cache whenever a rebuild needs a new one. Remove those in **Backups & files → Free up storage → Old compiler caches**; the cache in use, its pointer receipt and the source records of the staged and deployed client DLL stay protected. Large map/client/build trees take time. The backup is not encrypted and contains database accounts, credentials and client files: keep it private. Review the advertised login IP after moving devices. Only one TRASC runtime can occupy the local ports.

## Full rule editor

**Gameplay → Load database settings** loads the selected ruleset, inherited default rules and the imported source definitions. Categories are collapsed and fields are created when opened. Search matches names and descriptions. The current pinned server source defines 1,122 rules in 47 categories, including Custom. Definitions from a newly imported revision may differ from still-deployed binaries; build/deploy the matching source when testing newly introduced rules.

The editor enforces boolean/integer/real types, SQL field length, server numeric representation, the XP penalty fraction, documented constraints such as the 2.5 tradeskill minimum, and the source-documented death-loss table index. It does not invent a universal range for every percentage, level or setting containing Min/Max. Source-unknown database rules remain editable text, with their notes shown. Negative disable sentinels and the tiny final raid multiplier are retained. Only modified values are written to the selected ruleset; inherited values are not silently materialized as overrides. Invalid batches list field names and save nothing. A SQL snapshot precedes valid rule writes.

## Reversible Nektulos repair

After importing the complete maps, stop the server and select **Fixes → Nektulos map fix → Apply legacy Nektulos maps**. Both `maps/legacy/base/nektulos.map` and `maps/legacy/nav/nektulos.nav` must exist and be nonempty. Original active files are preserved under `backups/nektulos/<timestamp>/`, then the legacy pair replaces `maps/base/nektulos.map` and `maps/nav/nektulos.nav`. Applying twice retains the original backup. **Revert Nektulos** restores the pair (or removes a destination that was originally absent), preserving intervening edits in another backup. Restart the server after either action. Water files and database spawn elevations are unchanged.

## Client groundwork

Open the runtime, then use **Client → Choose client ZIP**. The archive must contain one Windows `eqgame.exe`; wrapper folders and case variations are recognized. `dinput8.dll` presence/hash is recorded without claiming that it loads. The imported client lives in `client/current`, with one previous client retained. The app deletes only its temporary incoming ZIP after the import attempt; Android's source document is never deleted.

Bindings work without a running Linux runtime. Each gamepad button, trigger, D-pad and stick direction can target a keyboard key, mouse button, pointer direction or wheel step. Profiles include stick deadzone and pointer speed. Two physical inputs sharing a key keep it held until both release. Capture is limited to the client input area; focus loss, leaving Client, disconnection or changing profiles releases held inputs. The same profile also feeds the native Wine display. The diagnostic canvas remains available for checking bindings separately. See [embedded client milestone](docs/client-runtime.md) for setup, launch, diagnostics and current limitations.

Development continuation: [handoff](docs/HANDOFF.md).


### Client connection and controller menus (0.6.35 beta)

The Client tab offers per-world **eqhost.txt** address editing, with port preservation and protected originals for Restore. Prepare retains existing host files. Custom additionally offers a reversible 4 GB/Large Address Aware patch for the imported 32-bit eqgame.exe. LB/RB cycle launcher tabs, the left stick or D-pad selects cards and controls, A accepts or opens the keyboard, and B collapses cards. See [the beta guide](docs/client-customization-0635.md) for device checks.
