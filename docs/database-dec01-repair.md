# December 1 database import repair for Beta 0.7.1

The December 1 upstream `release-peq.zip` has two malformed copies of its
introductory comment. The text describing the database name spans physical
lines 9–12 and 21–24 without SQL comment prefixes. MariaDB therefore reads a
stray backtick, `release_peq`, another backtick and a closing parenthesis as SQL.
The Thor report fails with `ERROR 1064 (42000) at line 9`, before importing any
tables. The MariaDB sandbox-mode comment immediately after the preamble is not
the reported syntax error.

The exact upstream archive has SHA-256
`3908a260b68d2507d4a470bf1a29bf8ee7a3840943c3b66c5482280018a7e836`.
It is the asset from upstream tag `release-2026-12-01`; newer source trees do not
track the database ZIP. Do not substitute a raw repository URL for this asset.

## What the repair changes

`scripts/repair-dec01-seed.py` accepts only that exact archive. It repairs the
introductory comment, removes its duplicate, and retains the user's four
previously chosen default rules:

| Rule | Upstream seed | TRASC seed |
| --- | --- | --- |
| `Custom:AbsolutePetLimit` | `15` | `9` |
| `Custom:StarvationDeath` | `true` | `false` |
| `Custom:NPCWeaponModelProcs` | `true` | `false` |
| `Custom:BazaarExileUnauthedClients` | `true` | `false` |

All other SQL after the preamble stays byte-identical, including schema,
content, version markers, comments and the disabled `Bots:Enabled` default.
The script emits a separate JSON receipt with original/repaired ZIP and SQL
hashes and a reversible-change check of the complete SQL body. It never
modifies the input archive.

## Import into the existing app

1. Keep **TRASC Server Beta 0.7.1** installed. Stop the client and server, and
   select the **Custom** profile.
2. In **Setup → Database**, choose the repaired ZIP, select its `release-peq.sql`
   entry, and import. If the app still marks a database as imported, enable its
   existing replacement option; that path makes a backup first. This is a fresh
   world seed, so reimporting replaces the current world database.
3. With the owned client already imported, open **Updates → Download and review
   matched update → Install matched update**. Complete this even if the server
   was previously built manually. It initializes the absent bot tables, brings
   the database to core **9333**, bots **9054**, custom **536**, refreshes scripts,
   opcodes and the client DLL, exports all four client data files, and rebuilds
   item/spell shared memory. Review any reported local-file conflicts before
   proceeding.
4. Create a local login account and character in this fresh world. For offline
   companions, log out and stop the client/server, enable `Bots:Enabled` in
   **Gameplay → All server rules**, then use **Companions → Review storage →
   Back up & enable** when requested. Select the character and use the existing
   review/generation controls.

The APK, native server executables and client DLL do not require recompilation
for this SQL repair. The matched installer supplies their already-qualified
versions and regenerates the database-dependent files. Do not repeat the long
on-device source build solely to retry this import.

## Reproduce the repaired archive

```sh
curl --fail --location --retry 3 \
  https://github.com/saltamontes5k/Triptych-Triumvirate/releases/download/release-2026-12-01/release-peq.zip \
  --output release-peq-original.zip
python3 scripts/repair-dec01-seed.py \
  --source release-peq-original.zip \
  --output release-peq-2026-12-01-trasc-fixed.zip
```

The `qualify-dec01-seed.yml` workflow extracts the backend directly from the
published, checksum-locked Beta 0.7.1 APK. It reproduces the original line-9
error, then retries with the repaired seed in the same workspace. It exercises
the full 448-table import, real ARM64 matched installer, migrations, saved
rules, all four client exports, shared memory, native companion creation and
persistence across a database restart with networking disabled. Its client
fixture verifies file installation; it does not substitute for physical Thor
gameplay, zoning or companion summoning acceptance.

Qualification [run 47295819637](https://github.com/Russianranger/trasc-server-android/actions/runs/47295819637) passed. The verified importable ZIP SHA-256 is
`069b49ef2bfdb72bcebfd43762dbd99341cb40671a61f36138df5ee35bc48617`.
The complete receipt is [database-dec01-verification.json](database-dec01-verification.json).
