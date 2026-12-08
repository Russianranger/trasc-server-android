# TRASC Android 0.9.2 beta

[Download the signed arm64 APK](https://github.com/Russianranger/trasc-server-android/releases/download/v0.9.2-beta/trasc-server-android-beta-0.9.2.apk) and install it over 0.9.1. Keep the existing app and data.

## Enable Move once

Stop the game and local server. In **Manage → Updates & builds**, choose **Build imported source**. After the build finishes, choose **Deploy successful build** and start the game. Existing staged builds lack the new inventory handler. No database reimport or client DLL rebuild is needed.

This feature supports the reviewed Triptych Custom (`8dd1cd0`) and Traditional (`4aceae1`) server sources. Use the matching source if your installation has only prebuilt binaries. Existing servers and TAKP keep the Live EQ controls.

## Move or swap

1. Select **Inventory → Bags → Move**. Tap an item, then an empty slot to move it or an occupied slot to swap. Both stacks stay whole, including when they contain the same item. No split or merge prompt appears.
2. Choose **Open bag** to look inside a pack while moving. Use **Back** to choose another pack. Tap a pack tile directly to move the pack itself. The corresponding windows can stay closed in EQ.
3. Tap the selected source again to cancel the selection. **Done** exits Move mode.

The running zone validates the slots and handles the move. The launcher checks the saved result. Finish trades, clear the game cursor and use the main game for items that require attunement. If the result is uncertain, check both slots before trying again. GM characters may see the server’s slot resynchronization notice when the client refreshes.

[Second-screen guide](https://github.com/Russianranger/trasc-server-android/blob/v0.9.2-beta/docs/second-screen-090.md) · [Build and tests](https://github.com/Russianranger/trasc-server-android/actions/runs/48013537998) · [Move preview](https://github.com/Russianranger/trasc-server-android/releases/download/v0.9.2-beta/move.png)

Android 13 virtual display tests and simulated inventory operations passed. Both server adapters compiled against the pinned ARM64 sources. The preview uses sample inventory. A live handheld session is still needed to verify in-game behavior.

APK SHA-256 `7e24ff9475925458ab06c5c57b82da07e21c583e19e885cc8e6aabb96bae765b`
