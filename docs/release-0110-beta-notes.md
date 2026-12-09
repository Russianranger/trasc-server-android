Install this APK over the signed 0.10.0 beta. Open **Play** to return to your current world, or **World profile → Add world** to set up one of three additional named worlds. Each world keeps its own database and characters. The existing client options carry forward. Project Hailstone's Windows launch path is experimental, and The Outer Brood supports import and identification. Full play with either client still needs a compatible server and client runtime.

## Offline server builds

Open **Setup → Offline runtime archive** to download the pinned ARM64 runtime, then choose **Save runtime archive** to keep a copy on your device or SD card. Triptych has its own archive. Traditional and TAKP use the same verified installer. The launcher continues to use an already installed runtime. Older installations can show an unknown original archive until a verified installation records its origin.

Open **Manage → Updates & builds → Offline build → Check readiness** after importing source. The result shows the selected world, revision and next action. Traditional can fetch its pinned websocketpp headers during source acquisition, reuse a verified copy, or accept an offline archive via **Import websocketpp**. Use **Export prepared source** to transfer the source and dependencies to another device. A fork with different build inputs can qualify through **Verify with clean build**. Configure and compile run with networking disabled.

A new local world also needs its database and game content. Use a session backup to transfer installed data and characters. Your current server can continue running its deployed binaries after the APK upgrade.

## User guide

Open **User guide** in the launcher header or follow a short help link beside the current task or error. Searchable topics cover first setup, updating an existing world, runtime and source archives, missing dependencies, deploy, backup, restore, and logs. Close the guide or press Android Back to return to the same screen.

## ARM64 runtime archives

- [Triptych runtime archive](https://github.com/Russianranger/trasc-server-android/releases/download/runtime-custom-93794b6b5c9d713a/runtime-arm64.tar.gz)
- [Traditional and TAKP runtime archive](https://github.com/Russianranger/trasc-server-android/releases/download/runtime-traditional-7d6f7b7b7c4d5920/runtime-arm64.tar.gz)

The release archives preserve the qualified image bytes. New image recipes select Debian packages from the December 1, 2026 snapshot and pin the ARM64 base image by digest.

## Verification

Fresh named Triptych, Traditional and TAKP worlds each imported a prepared source archive, compiled, deployed and started on ARM64 with only loopback available. An Android 13 emulator upgraded a 0.10.0 test installation and retained its selected world and inventory-move receipt. Physical AYN Thor gameplay remains untested for this release. [ARM64 offline builds](https://github.com/Russianranger/trasc-server-android/actions/runs/48389411193) · [Android and launcher checks](https://github.com/Russianranger/trasc-server-android/actions/runs/48391421745)
