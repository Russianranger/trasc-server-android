Install the signed 0.12.0 beta over 0.11.0. Your existing worlds and version 1 templates continue to work.

## Share a custom world

A version 2 template can identify the server fork and revision, list its build dependencies and world files, and declare supported client builds by executable SHA-256. A maintainer can provide a download address or ask players to supply a file locally. Each file has an expected filename and SHA-256.

Download the [Traditional PEQ example template](https://github.com/Russianranger/trasc-server-android/releases/download/v0.12.0-beta/traditional-peq.json) to load a pinned database, quests and a RoF2 executable fingerprint. Standard setup also asks for maps, server assets and the player’s client.

Open **World profile → Add world → Import template file**, review the requirements, and choose a name. Open the new world’s **Setup** checklist to supply its files. TRASC verifies the bytes before it uses them. Applying a database or content file is a separate action. The checklist shows how the installed client matches the template.

Build dependencies can travel with the prepared source ZIP for offline use. Once the local runtime, source, dependencies, database and content are ready, build the selected world, deploy the successful build, and start the server. A template contains setup choices and file references. Use a session backup to transfer existing characters.

## Verification

A representative Traditional fork compiled a translation unit that includes a header supplied only by its template dependency. It imported the pinned PEQ seed and quests, applied maps and assets, deployed and started with only loopback available. A separate named world imported its prepared source and recovered the dependency without inheriting the database. Guided TAKP setup preserved declared maps while preparing its server assets.

An Android 13 emulator upgraded a 0.11.0 test world and retained its inventory-move build. Physical AYN Thor gameplay has yet to be tested on this release.

[Launcher and Android upgrade checks](https://github.com/Russianranger/trasc-server-android/actions/runs/48473393281) · [ARM64 offline build and startup checks](https://github.com/Russianranger/trasc-server-android/actions/runs/48473393276)
