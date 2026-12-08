## Left-stick navigation

Moving the left stick now highlights a single launcher control. The launcher handles stick movement directly and disables Android’s full-screen focus highlight on its WebView. Tap the screen to clear the controller ring.

- Use the left stick or D-pad to move, A to select, and B to go back.
- Hold a direction to repeat. Center the stick to stop. Small movements near center are ignored, and diagonal movement picks one direction at a time.
- Gameplay bindings, server components, installed worlds and setup progress are unchanged.

**Updating from 0.8.0** — Install the ARM64 APK over the existing app. Keep your app data. No database reimport or server rebuild is needed for this fix.

**Handheld check** — In Manage → Setup, move between New setup, Use existing files and Restore a backup. Moving the stick alone should leave the selected setup path unchanged. The page should stay at normal brightness, including after switching back to touch.

**Validation** — The [automated checks](https://github.com/Russianranger/trasc-server-android/actions/runs/47981419156) passed, including Android 13 emulator navigation with simulated joystick input and a browser test of interrupted setup and touch input. Physical handheld testing is still pending.

APK SHA-256
`daaa83aba8866655b825ba642ebd69df403fcd8db6e71afa60beb5390ce079cf`
