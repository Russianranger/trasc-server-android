# TRASC Android 0.9.1 beta

[Download the signed arm64 APK](https://github.com/Russianranger/trasc-server-android/releases/download/v0.9.1-beta/trasc-server-android-beta-0.9.1.apk) and install it over 0.9.0. Keep the app installed and retain its data. No server rebuild, database import or game reinstall is needed.

## Second screen

- **Class** on Custom worlds now has **Choose icon**. Pick one of the 16 classes for each character, even when the server reports Bard. **Use server class** restores automatic selection. This is a display preference only.
- **Original EQ animations** work in both themes. Use **gear → Second screen → Import StoneUI art ZIP** with a compatible original or RoF2 archive. The game skin stays unchanged. Compatible installed art also works. Built-in emblems animate when traditional artwork is unavailable. Game artwork is not included in this download.
- **Hotkeys** lets you switch between **Bar 1**, **Bar 2**, **Spells** and your existing **Keys**. The first three show live labels, graphics and cooldowns from the game. Spells also reads saved memorized spell names. Keep the corresponding slots visible and clear on the main display. Check each preview, use **Align** to adjust the slot positions and count, then **Enable taps**. A window covering those slots can receive the click.
- **Inventory** opens to a searchable **Bags** grid with gear, stacks and pack contents. **Show in EQ** can locate a unique visible icon without clicking it. Open the bag in the game if necessary. Saved item and spell data may lag behind gameplay.
- **Live EQ** handles moves, item use and stack quantities in the game. Choose **Focus** and tap a bag anywhere to magnify it without interacting. **Follow** tries to bring new dialogs into view. Use **Back** to return to the previous position or **Fit** to see the entire game if a dialog is missed.

[Second-screen guide](https://github.com/Russianranger/trasc-server-android/blob/v0.9.1-beta/docs/second-screen-090.md) · [Build and tests](https://github.com/Russianranger/trasc-server-android/actions/runs/48008879309)

## Verification

The Android 13 emulator tests exercise a virtual secondary display. Preview PNGs use test data and synthetic game frames. Alignment, dialog detection and item actions still need confirmation in a live handheld session.

APK SHA-256 `d92bbc7f6c8319b4ca74738e0d75febbd7bc8ef6f1133d13c6a2139dd6a11524`
