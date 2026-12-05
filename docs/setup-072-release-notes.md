# TRASC 0.7.2 beta — setup and profile verification

This launcher update puts server and client setup on one continuous page and saves verification with each profile. Install over the permanent-signed 0.7.1 APK; the application ID and signing identity are unchanged. No database reimport, server rebuild or client-tool rebuild is needed for this interface update.

- Stop runtime, Stop server and Stop client use the same red styling.
- Panels can be collapsed with touch, keyboard or controller; expansion is remembered per profile. Each section offers Expand all and Collapse all. Completed setup groups fold when the user has not chosen to keep them open.
- Setup reuses the actual import, matched update, build, client preparation and local-account forms inline. Unsaved inputs and existing safeguards remain attached to those controls. A reviewed task list executes through the backend worker, records completed work, and verifies results. Pause after current task waits for a safe boundary and resuming reviews only the remaining work; reopening the page does not restart a completed task.
- Check installed setup reads the installed release, database migration versions, map receipts, scripts/opcodes, client executable, exported client data, local endpoint, stored gameplay rules and offline companion adapter/storage. Found files, unknown results, completed work and verified checks have distinct states. Results and timestamps persist; affected checks refresh after mutations.
- Database checks open only an already initialized database. They do not seed a database, run migrations, reset gameplay rules, create login accounts or generate companions. Custom/Traditional offline companion checks inspect the installed zone/adapter hash and transactional storage without initializing the companion identity table.
- Single Profile Restore replaces the former complete-session label. All Profile Restore replaces all-world restore. Corresponding exports are Single Profile Backup and All Profile Backup. Archive formats are unchanged, including older supported backups.
- Restore shows the archive scope, profile list, date, launcher version, unpacked size and replacement impact before activation. It obtains fresh results after restoration, independently for every included profile, and rejects verification badges inherited from the backup. Profiles omitted from an all-profile archive retain their data.
- Fresh Custom setup uses the pinned matched package after the chosen database and owned client are present; local file conflicts stop the plan for inline review. Manual compilation remains available. Traditional and TAKP retain their own build paths.
- Follow active task can be disabled. Start server & launch client is an explicit action after required checks pass. User confirmations of world entry and companion summoning are recorded separately from automated verification.
- Existing source-comparison tools remain available separately from installed-release verification. An upstream update does not by itself make a working installed release invalid.

## First use

Open Manage → Setup and choose Check installed setup. Stop the client and server first for a consistent database check. Open an item marked Needs input or Needs attention to review its remedy on this page. Review remaining tasks shows the exact operations before Run reviewed tasks & verify applies them. Existing files, accounts, saved rule values and companion rosters are retained unless a separate replacement operation is explicitly selected.

Custom updates continue to use the qualified matched 0.7.1 bundle: server source `8dd1cd0cf4ac092cc746348fa0d51a34808b43e7`, bundle SHA-256 `ddc6c50505dbfeca0bab021d363f8125ae33a170d8466d24938eb8f6a3988628`. The native Android payload is reused byte-for-byte from the permanent-signed 0.7.1 APK. Gameplay choices are inspected, not written by verification: the stored pet limit, starvation setting, weapon-proc setting and unauthenticated-client exile rule remain authoritative.

## Verification scope

Automated checks qualify the launcher flows and installed-file/database evidence. World entry, zoning and in-game companion summoning still require a device session; no new Thor gameplay measurement is claimed. Runtime-closed results are explicitly labeled Saved results. Database checks defer while the game server is running. A failed or interrupted task remains incomplete, with its previous successful work retained.
