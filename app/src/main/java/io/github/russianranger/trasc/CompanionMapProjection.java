package io.github.russianranger.trasc;

/** North-up EQ .txt map space. The client stores (-worldX, -worldY) in its map files. */
final class CompanionMapProjection {
    private static final int FIT = 0, TRACK = 1, FREE = 2;
    private int mode = FIT;
    private float minX, minY, maxX, maxY;
    private float width = 1f, height = 1f, pad;
    private float midX, midY, fit = 1f, magnification = 1f;
    private float playerX, playerY;
    private boolean chart, player;

    void clear() {
        chart = player = false;
        fit();
    }

    static boolean valid(float x, float y) {
        // Leave room for huge outdoor zones but reject malformed map data.
        return Math.abs(x) <= 10_000_000 && Math.abs(y) <= 10_000_000;
    }

    static float rotation(float heading) {
        // Server headings increase towards +world X (west). Canvas rotation is clockwise.
        return -(heading % 512f) * 360f / 512f;
    }

    void add(float x, float y) {
        if (!valid(x, y)) return;
        if (!chart) {
            minX = maxX = x;
            minY = maxY = y;
            chart = true;
            return;
        }
        minX = Math.min(minX, x);
        maxX = Math.max(maxX, x);
        minY = Math.min(minY, y);
        maxY = Math.max(maxY, y);
    }

    void resize(float w, float h, float padding) {
        width = Math.max(1f, w);
        height = Math.max(1f, h);
        pad = Math.min(Math.min(width, height) * .25f, Math.max(0f, padding));
        refit();
    }

    void position(float worldX, float worldY) {
        player = valid(worldX, worldY);
        if (player) {
            playerX = -worldX;
            playerY = -worldY;
        } else if (mode == TRACK) mode = FIT;
        refit();
    }

    private float lowX() { return player ? Math.min(minX, playerX) : minX; }
    private float lowY() { return player ? Math.min(minY, playerY) : minY; }
    private float highX() { return player ? Math.max(maxX, playerX) : maxX; }
    private float highY() { return player ? Math.max(maxY, playerY) : maxY; }

    private void refit() {
        if (!chart) return;
        fit = Math.min((width - 2 * pad) / Math.max(1f, highX() - lowX()),
                       (height - 2 * pad) / Math.max(1f, highY() - lowY()));
        if (mode == FIT) {
            midX = (lowX() + highX()) * .5f;
            midY = (lowY() + highY()) * .5f;
            magnification = 1f;
        } else if (mode == TRACK) {
            midX = playerX;
            midY = playerY;
        } else constrain();
    }

    void fit() { mode = FIT; refit(); }

    void recenter() {
        if (!player) { fit(); return; }
        mode = TRACK;
        refit();
    }

    void pan(float dx, float dy) {
        if (!chart || !Float.isFinite(dx) || !Float.isFinite(dy)) return;
        mode = FREE;
        midX -= dx / scale();
        midY -= dy / scale();
        constrain();
    }

    void zoom(float factor, float x, float y, boolean pinch) {
        if (!chart || !Float.isFinite(factor) || factor <= 0f) return;
        float previous = scale();
        magnification = Math.max(1f, Math.min(128f, magnification * factor));
        if (magnification == 1 && factor <= 1) { fit(); return; }
        if (pinch) {
            // Keep the point between the two fingers stationary.
            mode = FREE;
            midX += (x - width / 2f) * (1 / previous - 1 / scale());
            midY += (y - height / 2f) * (1 / previous - 1 / scale());
            constrain();
        } else if (mode == FIT) {
            if (player) recenter();
            else mode = FREE;
        }
    }

    private void constrain() {
        float gap = pad / scale();
        midX = Math.min(highX() + gap, Math.max(lowX() - gap, midX));
        midY = Math.min(highY() + gap, Math.max(lowY() - gap, midY));
    }

    boolean hasPlayer() { return player; }
    boolean hasChart() { return chart; }
    float scale() { return fit * magnification; }
    float x(float mapX) { return width * .5f + (mapX - midX) * scale(); }
    float y(float mapY) { return height * .5f + (mapY - midY) * scale(); }
    float markerX() { return x(playerX); }
    float markerY() { return y(playerY); }
}
