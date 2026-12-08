# Second screen

Second screen is optional and starts off for each world. Install 0.9.0 over the signed 0.8.2 beta and keep the existing app data. No server rebuild, new game installation or database import is needed.

## Set up the lower display

1. Turn on the lower panel and use extended display mode. Android must expose the panel as a presentation display. A mirrored panel cannot show separate controls.
2. Select your world and open **Settings → Second screen**. Turn it on and choose **Classic StoneUI** or **Dark fantasy**. Choose the starting view or keep **Last used**.
3. Start the game. You can also use the in-game **gear → Second screen** to see the display status, change styles, customize hotkeys or turn the panel off. Close the gear menu to resume input.

The launcher chooses an eligible secondary display and keeps controller focus on the game. The panel closes when you leave the game view or disconnect the display. On a single-screen device the game works normally. A non-touch display can show the panel but cannot operate its buttons. If a custom Android build omits presentation support, the gear menu reports that the display is unavailable.

## Switch views

**Map** reads EverQuest map lines and labels from the installed client’s maps folder. Drag or pinch to explore, use **Fit** for the entire zone, or **Center** for your character. The marker shows the last server save or the last logged location and can lag behind movement. To request a new position, enable logging with `/log on` in EQ, then tap **Locate · /loc**. This types the command in the client and cancels a chat draft, so finish typing first. If your client has an in-game map, choose **Game map** for the live game view and press **Map · M** to toggle its map. **Chart** returns to the local drawing.

**Inventory** shows the live game. Press **Bags · I** if the inventory window is closed. Pinch to zoom, pan with two fingers and tap **Fit** to reset. **Stone** frames the standard 1280 × 720 StoneUI inventory. The two live views remember separate crops. Tap an item and its destination, or drag between slots where the client supports dragging. Hold to right-click, or tap **Use** and then the item once. Close mouse look and release other held buttons before using touch. The game still enforces restrictions on moving or activating an item.

**Class** shows the current character, level and primary class. On Triptych the original class takes precedence over additional multiclass choices. Classic mode can read the first emblem frame from a compatible installed RoF2 StoneUI skin. Both themes include original fallback emblems for all 16 classes. You can use either style without installing or switching a game skin.

**Hotkeys** sends a single game key per tap. The initial twelve buttons send 1 through 0, minus and equals. In **gear → Second screen → Customize hotkeys**, choose keys that match your game bindings, label the buttons, or turn unused slots off. Close game chat first. Nothing is cast or clicked just by switching tabs.

## Scope

Inventory and Game map share the game window and cursor with the top display. Opening a window affects both displays. Game bindings, class rules and in-game UI layouts remain under the client's control. This release adds no gameplay service or external network dependency. It does not edit inventory records in the database. The chart and class views read the active session from local server logs and character data. They wait for a known character instead of selecting the most recently saved character. The live views sample the existing framebuffer only while visible.
