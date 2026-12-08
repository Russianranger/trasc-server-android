package io.github.russianranger.trasc;

import java.util.HashMap;
import java.util.Map;

/** Main-thread input ownership. The actual EQ client decides what a key or click does. */
abstract class CompanionControl {
    // The client polls input. Sending down and up in one UI tick can lose the press.
    private static final int KEY_MS = 120, CLICK_MS = 95, DRAG_MS = 60;
    private static final String POINTER = "companion:touch";
    private final DisplayInput input;
    private final Map<String, Runnable> releases = new HashMap<>();
    private int generation;
    private boolean pressed, dragging, moving, ending;
    private int x, y;

    CompanionControl(DisplayInput input) { this.input = input; }

    abstract boolean ready();
    abstract void after(int milliseconds, Runnable runnable);

    boolean tap(String action) {
        if (!ready() || action == null) return false;
        int symbol = DisplayInput.symbol(action);
        String owner = "companion:" + action;
        if (symbol == 0 || releases.containsKey(owner)) return false;
        Runnable release = new Runnable() {
            @Override public void run() {
                if (releases.remove(owner, this)) input.key(owner, symbol, false);
            }
        };
        releases.put(owner, release);
        input.key(owner, symbol, true);
        after(KEY_MS, release);
        return true;
    }
    boolean canPoint() { return ready() && !input.anotherPointerHeld(POINTER); }

    private boolean down(int x, int y, boolean right) {
        if (!canPoint()) return false;
        cancelPointer();
        input.position(x, y);
        input.mouse(POINTER, right ? 4 : 1, true);
        pressed = true;
        return true;
    }
    private void releaseAfter(int delay) {
        final int stroke = generation;
        after(delay, () -> {
            if (stroke == generation) cancelPointer();
        });
    }
    boolean click(int x, int y, boolean right) {
        if (!down(x, y, right)) return false;
        releaseAfter(CLICK_MS);
        return true;
    }
    boolean beginDrag(int startX, int startY) {
        if (!down(startX, startY, false)) return false;
        dragging = true;
        x = startX;
        y = startY;
        final int stroke = generation;
        // Keep the source under the cursor for a poll, including a very quick drag.
        after(DRAG_MS, () -> {
            if (stroke != generation) return;
            if (!canPoint()) { cancelPointer(); return; }
            moving = true;
            input.position(x, y);
            if (ending) releaseAfter(DRAG_MS);
        });
        return true;
    }
    void drag(int toX, int toY, boolean end) {
        if (!dragging || ending) return;
        if (!canPoint()) { cancelPointer(); return; }
        x = toX;
        y = toY;
        ending = end;
        if (moving) {
            input.position(x, y);
            if (end) releaseAfter(DRAG_MS);
        }
    }
    void cancelPointer() {
        generation++;
        if (pressed) input.mouse(POINTER, 1, false);
        pressed = dragging = moving = ending = false;
    }
    void cancel() {
        cancelPointer();
        for (String owner : releases.keySet()) input.key(owner, 0, false);
        releases.clear();
    }
}
