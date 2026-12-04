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

## Clean installation with the permanent signing identity

This APK is **TRASC Server**, application ID `io.github.russianranger.trasc.release`.
It has a new permanent signer and separate storage from **TRASC Server Preview**.
Stop the old app's client, server and runtime before starting the new app because
both use the same local ports. Uninstalling the old app is optional.

1. Install the APK and select **Custom**. Use **Setup** to install/start its runtime.
2. For a repeatable fresh world, download the [qualified Custom database seed](https://raw.githubusercontent.com/Russianranger/Triptych-Triumvirate/8f6ca0795f424a7b4eab750ff38fc6473d48375c/Release-NMS-Server/database/release-peq.zip),
   import the ZIP through Setup, and select `release-peq.sql` in the database picker.
   Its ZIP SHA-256 is `4ed5c2f19f7cd1553ca6bdcc1b71ee766e9eb7acc273d806d3710542c0f2442e`.
   For the newer December 1 seed and its import error, see the
   [database repair instructions](database-dec01-repair.md).
3. Import your owned RoF2 client ZIP and server maps using the existing Setup tools.
   Prepare the client runtime through Client setup. Keep the local endpoint
   `127.0.0.1:5999`.
4. Open **Updates → Download and review matched update → Install matched update**.
   This installs all eight prebuilt servers, scripts, opcodes and the rebuilt
   client DLL. No source compilation or Microsoft SDK import is needed for this release.
   The installer creates the missing bot schema locally, runs the actual database
   migrations, exports all four client data files to both client locations and
   generates shared memory.
5. Complete the existing client compatibility review, including the 1,440-slot
   spellbook patch when requested. The 4GB patch and supported controller/client
   setup tools remain available. Create a local login account, then start the
   Custom server and client.

For offline companions, create a character in-game and log out. Stop the game
and server, then enable `Bots:Enabled` in **Gameplay → All server rules** if it
is off. Open **Companions**, use **Review storage → Back up & enable** if requested,
select your character, add companions, and use **Review generation → Generate bots**.
The matched installer upgrades the bot schema even when the saved bot rule is
disabled, then restores that saved preference. Generation runs through the
qualified native server utility and persists across database restarts.

A full session restore is optional: restore it through Setup before applying the
matched update. Existing worlds retain their saved rule values and bot rosters.
Review any listed local-file conflicts before applying. After an interruption,
return to Updates and resume the pending matched update.

Download requires a connection once. The cached update and subsequent gameplay work offline.
The source/build controls remain available for later development. TAKP and Traditional worlds
are not changed by this Custom update.

The upstream inventory Evolution tab and optional new gameplay interfaces are included.
This release does not rewrite eqgame.exe; retain the existing 4GB and 1440-slot patches.

Build/fixture verification is recorded in the matched archive. Physical Thor/Odin gameplay,
zoning and inviting the existing bots still need device acceptance.

An interrupted SQL migration restarts from the verified pre-update database backup. This prevents a partially applied migration from being mistaken for a completed one. File-copy and client-export interruptions resume at their own phases. The server remains stopped until the entire matched update succeeds.
