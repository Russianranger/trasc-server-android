# Second screen

Second screen is optional and starts off for each world. Install 0.9.2 over your signed beta and keep the existing app data. Only the new Move control needs updated server binaries. The client, database, quests and artwork can stay in place.

## Set up the lower display

1. Turn on the lower panel and use extended display mode. Android must expose the panel as a presentation display. A mirrored panel cannot show separate controls.
2. Select your world and open **Settings → Second screen**. Turn it on and choose **Classic StoneUI** or **Dark fantasy**. Choose the starting view or keep **Last used**.
3. Start the game. You can also use the in-game **gear → Second screen** to see the display status, change styles, customize hotkeys or turn the panel off. Close the gear menu to resume input.

The launcher chooses an eligible secondary display and keeps controller focus on the game. The panel closes when you leave the game view or disconnect the display. On a single-screen device the game works normally. A non-touch display can show the panel but cannot operate its buttons. If a custom Android build omits presentation support, the gear menu reports that the display is unavailable.

## Switch views

**Map** reads EverQuest map lines and labels from the installed client’s maps folder. Drag or pinch to explore, use **Fit** for the entire zone, or **Center** for your character. The marker shows the last server save or the last logged location and can lag behind movement. To request a new position, enable logging with `/log on` in EQ, then tap **Locate · /loc**. This types the command in the client and cancels a chat draft, so finish typing first. If your client has an in-game map, choose **Game map** for the live game view and press **Map · M** to toggle its map. **Chart** returns to the local drawing.

## Bags and item actions

**Inventory → Bags** shows the active character’s saved items, bag contents, stack counts and gear. Tap a pack to look inside. Use **Find** to search with the lower panel’s keyboard. Use the refresh control after a change. Data comes from the local server and may lag the game. The browser excludes bank, trade and cursor slots.

### Move or swap whole stacks

1. To enable moves for the first time, stop the game and local server. In **Manage → Updates & builds**, use **Build imported source**, then **Deploy successful build** when compilation finishes. Start the game normally. Use your existing source. An older staged build lacks this feature. If you only have a prebuilt installation, import the matching server source first. The supported source revisions are Triptych `8dd1cd0` and Traditional `4aceae1` with their reviewed inventory handlers. Other builds and TAKP keep the existing live controls.
2. Open **Inventory → Bags → Move**. Tap an item, then an empty slot to move it or an occupied slot to swap the two items. Tap the selected source again to clear it. **Done** leaves Move mode.
3. In Move mode, use **Open bag** to look inside a pack. Use **Back** to leave it and choose another pack. Tapping a pack tile selects the pack itself. You can also switch between Carried and Equipped. The corresponding windows can stay closed on the main display.
4. Moves take the entire stack, even when swapping two stacks of the same item. No quantity prompt, splitting or merging occurs. The zone checks both slots, your cursor and the current game state. Use EQ for attunement, bank, trade or split-stack operations. If a result cannot be confirmed, check both slots in EQ before taking another action.

### Live item controls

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

Live item actions, hotbars and the game map use the existing game image and pointer. Move uses the running zone’s regular inventory handler, with a fresh check of both saved slots after the operation. The launcher never writes item, spell or class rows directly. Background reads and frame capture are limited to the selected panel.
