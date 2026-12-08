package io.github.russianranger.trasc;

/** One transform for drawing the entire client frame and mapping touches back to it. */
final class CompanionViewport {
    private int width, height, columns, rows;
    private float zoom = 1, left, top, scale;
    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(value, max));
    }
    private static float offset(float center, float span, int available) {
        if (span <= available) return (available - span) * .5f;
        return clamp(available * .5f - center * span, available - span, 0);
    }
    void size(int w, int h, int frameWidth, int frameHeight) {
        float x = centerX(), y = centerY();
        width = w;
        height = h;
        columns = frameWidth;
        rows = frameHeight;
        restore(zoom, x, y);
    }
    void restore(float factor, float x, float y) {
        zoom = Float.isFinite(factor) ? clamp(factor, 1, 8) : 1;
        if (width <= 0 || height <= 0 || columns <= 0 || rows <= 0) {
            scale = 0;
            return;
        }
        scale = Math.min((float)width / columns, (float)height / rows) * zoom;
        left = offset(Float.isFinite(x) ? x : .5f, scale * columns, width);
        top = offset(Float.isFinite(y) ? y : .5f, scale * rows, height);
    }
    void fit(float x, float y, float w, float h) {
        if (scale <= 0 || w <= 0 || h <= 0) return;
        float fit = Math.min(width / w, height / h);
        restore(fit / (scale / zoom), (x + w * .5f) / columns, (y + h * .5f) / rows);
    }
    void transform(float fromX, float fromY, float toX, float toY, float factor) {
        if (scale <= 0 || !Float.isFinite(factor) || factor <= 0) return;
        float ratio = clamp(zoom * factor, 1, 8) / zoom;
        float x = ((fromX - left) + (width * .5f - toX) / ratio) / (columns * scale);
        float y = ((fromY - top) + (height * .5f - toY) / ratio) / (rows * scale);
        restore(zoom * ratio, x, y);
    }
    float zoom() { return zoom; }
    float centerX() { return scale <= 0 ? .5f : (width * .5f - left) / (columns * scale); }
    float centerY() { return scale <= 0 ? .5f : (height * .5f - top) / (rows * scale); }
    float left() { return left; }
    float top() { return top; }
    float right() { return left + columns * scale; }
    float bottom() { return top + rows * scale; }
    boolean contains(float x, float y) {
        return scale > 0 && x >= 0 && x < width && y >= 0 && y < height &&
            x >= left && y >= top && x < right() && y < bottom();
    }
    int x(float screenX) { return (int)clamp((screenX - left) / scale, 0, columns - 1); }
    int y(float screenY) { return (int)clamp((screenY - top) / scale, 0, rows - 1); }
}
