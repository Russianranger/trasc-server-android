# Second screen

Second screen is optional and starts off for each world. Install 0.9.1 over the signed 0.9.0 or 0.8.2 beta and keep the existing app data. No server rebuild, new game installation or database import is needed.

## Set up the lower display

1. Turn on the lower panel and use extended display mode. Android must expose the panel as a presentation display. A mirrored panel cannot show separate controls.
2. Select your world and open **Settings → Second screen**. Turn it on and choose **Classic StoneUI** or **Dark fantasy**. Choose the starting view or keep **Last used**.
3. Start the game. You can also use the in-game **gear → Second screen** to see the display status, change styles, customize hotkeys or turn the panel off. Close the gear menu to resume input.

The launcher chooses an eligible secondary display and keeps controller focus on the game. The panel closes when you leave the game view or disconnect the display. On a single-screen device the game works normally. A non-touch display can show the panel but cannot operate its buttons. If a custom Android build omits presentation support, the gear menu reports that the display is unavailable.

## Switch views

**Map** reads EverQuest map lines and labels from the installed client’s maps folder. Drag or pinch to explore, use **Fit** for the entire zone, or **Center** for your character. The marker shows the last server save or the last logged location and can lag behind movement. To request a new position, enable logging with `/log on` in EQ, then tap **Locate · /loc**. This types the command in the client and cancels a chat draft, so finish typing first. If your client has an in-game map, choose **Game map** for the live game view and press **Map · M** to toggle its map. **Chart** returns to the local drawing.

## Bags and item actions

**Inventory → Bags** shows the active character’s saved items, bag contents, stack counts and gear. Tap a pack to look inside. Use **Find** to search with the lower panel’s keyboard. Use the refresh control after a change. Data comes from the local server and may lag the game. The browser excludes bank, trade and cursor slots.

**Show in EQ** opens the interactive view for a selected item. If the item is visible and TRASC can find a unique matching icon, it enlarges the area and briefly marks a possible match. Verify the item yourself. If its bag is closed, open it in EQ and tap **Locate** again. Duplicate or unavailable artwork may require manual focus. Image matching never clicks or moves an item.

**Inventory → Live EQ** controls the actual game. **Bags · I** sends I. If inventory is already open, leave it open. Tap an item and then its destination, or drag where supported. Hold to right-click, or tap **Use** then the item. Turn off mouse look and release other mouse controls first.

- Tap **Focus**, then point anywhere on the full game image to enlarge the bag or dialog at that location. This targeting tap sends no game click.
- **Follow** temporarily enlarges a newly detected window after an item action. This helps when a quantity picker opens outside your zoomed area. You still choose and confirm the quantity in EQ. **Back** returns to the preceding crop.
- If detection misses a dialog or follows a different change, use **Fit** to see the whole game, or tap **Focus**. You can turn Follow off. Pinch and use two fingers to pan. **Stone** frames the standard 1280 × 720 StoneUI inventory.

## Class and original animations

In Custom, enter the world, then tap **Class → Choose icon**. Pick any of the 16 classes for this character. **Use server class** resets the choice. Triptych may report Bard regardless of multiclass selections. The override changes only the companion display. Traditional and TAKP continue using the server class.

For the original animated artwork, open **gear → Second screen → Import StoneUI art ZIP** on the main display. Choose the original StoneUI or compatible RoF2 ZIP containing the complete class sheets. All 16 animations in the original and RoF2 packs are supported in both themes. The import only extracts supported textures into this world’s companion folder. The game skin and character settings are untouched. Choose **Use installed artwork** to remove the imported override. When compatible local artwork is unavailable, the panel uses its built-in animated emblems.

## Hotbars and memorized spells

Open **Hotkeys** and choose **Bar 1**, **Bar 2**, **Spells** or **Keys**. The first three views enlarge the actual visible buttons from the top display, including game labels, spell art and cooldown effects. Spells also shows the server's last saved spell names and available client icons. The game determines which action is currently assigned.

1. Keep the corresponding game bar visible and unobstructed. The presets expect two horizontal rows above chat on the left and vertical spell gems on the right.
2. Check the lower panel against the game. Tap **Align** if needed. Position the gold handles around just the slots and adjust the shape and count to match the game.
3. When the preview is correct, tap **Enable taps** for that bar. Each touch targets the center of the visible game slot. Disable taps or realign if the layout changes. A covering window can receive the click instead.

**Keys** retains the old twelve buttons and your saved bindings. They initially send 1 through 0, minus and equals. **Gear → Second screen → Customize hotkeys** lets you change keys, label buttons or turn slots off. Close chat before using keyboard bindings.

## Scope

Live item actions, hotbars and the game map use the existing game image and pointer. No client injection or server rebuild is needed. The launcher never writes items, spell gems or class changes to the database. Background reads and frame capture are limited to the selected panel.
