# TRASC Android Beta 0.7.1 — matched Triptych update

This release pairs the November Triptych features and fixes with the Android
launcher, all eight native ARM64 server executables, the rebuilt x86 dinput8
client add-on, scripts, opcodes, UI files and native database migrations.

The Android Lua build fix, local/LAN client behavior, disabled Discord relay,
camera/loading/particle/boat hooks, 4GB-patched client and 1440-slot spellbook
support are retained. Original Detours/DirectX libraries and four required map
compiler inputs omitted upstream are restored. Wine, FEX and graphics runtime
payloads retain the previously verified bytes.

Existing database gameplay rules are journaled and restored across migrations,
including custom rulesets. New upstream rules are added. Defaults retain a
nine-pet cap, nonlethal starvation, disabled NPC weapon-model procs and disabled
unauthenticated-client exile. Existing characters, bot rosters, inventory and
LoN card data are kept; the update does not import a replacement seed database.

Offline bot creation remains a native server operation with strict source and
binary checks, transaction guards, owner/inventory protection, limits and retry
handling. It does not synthesize bot rows in launcher SQL. The prior qualified adapter is
also retained byte-for-byte for existing Custom and Traditional deployments
until those worlds are rebuilt, so installing the APK alone does not disable
their working offline bot utilities.

## Updating an existing Custom world

1. Install this APK over the existing preview/Beta installation. Do not clear app data.
2. Stop the game and server. Open **Custom → Updates → Download and review matched update**.
3. Review any listed local edits or locked files. Those files are not overwritten automatically.
4. Select **Install matched update**. The launcher backs up the database and changed files,
   installs the matched files, runs migrations, restores saved rule values, exports the four
   client data files into both client locations, and regenerates shared memory.
5. Start the Custom server. If interrupted, return to Updates and choose **Resume matched update**.

Download requires a connection once. The cached update and subsequent gameplay work offline.
The source/build controls remain available for later development. TAKP and Traditional worlds
are not changed by this Custom update.

The upstream inventory Evolution tab and optional new gameplay interfaces are included.
This release does not rewrite eqgame.exe; retain the existing 4GB and 1440-slot patches.

Build/fixture verification is recorded in the matched archive. Physical Thor/Odin gameplay,
zoning and inviting the existing bots still need device acceptance.

An interrupted SQL migration restarts from the verified pre-update database backup. This prevents a partially applied migration from being mistaken for a completed one. File-copy and client-export interruptions resume at their own phases. The server remains stopped until the entire matched update succeeds.
