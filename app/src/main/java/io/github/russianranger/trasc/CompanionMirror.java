package io.github.russianranger.trasc;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;

/** A touchable crop of the current Wine display. Draw and touch always use the same transform. */
final class CompanionMirror extends View {
    private final CompanionGame game;
    private final CompanionViewport viewport = new CompanionViewport();
    private final SharedPreferences crops;
    private final String prefix;
    private final RectF bounds = new RectF();
    private final Paint imagePaint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final Paint notice = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int slop;
    private Bitmap frame, spare;
    private boolean active, armed, touching, dragging, pinching;
    private float downX, downY, pinchX, pinchY, distance;
    private long lastCapture, lastTouch;
    private int generation, frameWidth, frameHeight;
    private Runnable listener;
    private final Runnable refresh = this::capture;
    private final Runnable hold = this::rightClick;

    CompanionMirror(Context context, CompanionGame game) { this(context, game, "inventory"); }
    CompanionMirror(Context context, CompanionGame game, String cropId) {
        super(context);
        this.game = game;
        crops = context.getSharedPreferences("companion-crops", Context.MODE_PRIVATE);
        prefix = game.profile + "." + cropId + ".";
        slop = ViewConfiguration.get(context).getScaledTouchSlop();
        notice.setColor(0xfff8e6bd);
        notice.setTextSize(14 * getResources().getDisplayMetrics().density);
        notice.setTextAlign(Paint.Align.CENTER);
        setContentDescription("Live game view. Tap to click, hold to right-click, drag to move. Pinch and pan with two fingers.");
        setFocusable(false);
        setDefaultFocusHighlightEnabled(false);
    }

    void setRightClickListener(Runnable callback) { listener = callback; }
    boolean rightClickArmed() { return armed; }
    private void arm(boolean enabled) {
        if (armed == enabled) return;
        armed = enabled;
        if (listener != null) listener.run();
        invalidate();
    }
    boolean toggleRightClick() { arm(!armed); return armed; }
    private String cropKey() { return prefix + frameWidth + "x" + frameHeight + "."; }
    private void saveCrop() {
        if (frameWidth == 0 || getWidth() == 0 || getHeight() == 0) return;
        String key = cropKey();
        crops.edit().putFloat(key + "zoom", viewport.zoom()).putFloat(key + "x", viewport.centerX())
            .putFloat(key + "y", viewport.centerY()).apply();
    }
    private void changeZoom(float zoom) {
        if (frameWidth == 0) return;
        cancel();
        viewport.restore(zoom, viewport.centerX(), viewport.centerY());
        saveCrop();
        invalidate();
    }
    void zoomIn() { changeZoom(viewport.zoom() * 1.5f); }
    void zoomOut() { changeZoom(viewport.zoom() / 1.5f); }
    void resetZoom() { changeZoom(1); }
    boolean focusInventory() {
        // Optional StoneUI RoF2 720 preset from EQUI_Inventory.xml. Never assume
        // that any other skin, resolution, or a moved window is in this spot.
        if (frameWidth != 1280 || frameHeight != 720 || !hasFrame()) return false;
        cancel();
        viewport.fit(100 - 10, 50 - 10, 428 + 20, 500 + 20);
        saveCrop();
        invalidate();
        return true;
    }
    @Override protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        cancel();
        viewport.size(width, height, frameWidth, frameHeight);
    }
    private void setFrameSize(int width, int height) {
        cancel();
        frame = spare = null;
        frameWidth = width;
        frameHeight = height;
        viewport.size(getWidth(), getHeight(), width, height);
        String key = cropKey();
        viewport.restore(crops.getFloat(key + "zoom", 1), crops.getFloat(key + "x", .5f),
            crops.getFloat(key + "y", .5f));
    }

    @Override public void onVisibilityAggregated(boolean visible) {
        super.onVisibilityAggregated(visible);
        showing(visible && isAttachedToWindow());
    }
    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        showing(isShown() && getWindowVisibility() == VISIBLE);
    }
    @Override protected void onDetachedFromWindow() {
        showing(false);
        super.onDetachedFromWindow();
    }
    private void showing(boolean enabled) {
        if (active == enabled) return;
        active = enabled;
        generation++;
        removeCallbacks(refresh);
        if (enabled) post(refresh);
        else {
            cancel();
            frame = spare = null;
        }
    }
    private void unavailable() {
        if (frame != null || touching || dragging) cancel();
        frame = null;
        invalidate();
        postDelayed(refresh, 250);
    }
    private void capture() {
        if (!active) return;
        int w = game.width(), h = game.height();
        if (!game.ready() || getWidth() == 0 || getHeight() == 0 ||
            w < 1 || h < 1 || w > 4096 || h > 2160 || (long)w * h > 4194304) {
            unavailable();
            return;
        }
        if (w != frameWidth || h != frameHeight) setFrameSize(w, h);
        if (spare == null) spare = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Bitmap next = spare;
        final int ticket = generation;
        game.capture(next, ok -> {
            if (!active || ticket != generation) return;
            if (!ok || !game.ready() || w != game.width() || h != game.height()) {
                unavailable();
                return;
            }
            spare = frame;
            frame = next;
            lastCapture = SystemClock.uptimeMillis();
            invalidate();
            // Only request frames on a visible mirror. Slow down between gestures.
            postDelayed(refresh, touching || lastCapture - lastTouch < 1000 ? 60 : 155);
        });
    }
    boolean hasFrame() {
        return active && frame != null && game.ready() && frameWidth == game.width() &&
            frameHeight == game.height() && SystemClock.uptimeMillis() - lastCapture < 750;
    }
    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        canvas.drawColor(0xff0c0d10);
        if (!hasFrame()) {
            String message = game.ready() ? "Waiting for a game frame…" : "Return to the game to use this view.";
            canvas.drawText(message, getWidth() * .5f, getHeight() * .5f, notice);
            return;
        }
        bounds.set(viewport.left(), viewport.top(), viewport.right(), viewport.bottom());
        canvas.drawBitmap(frame, null, bounds, imagePaint);
        if (!game.canPoint()) {
            canvas.drawText("Release other mouse controls to use touch.", getWidth() * .5f, getHeight() - notice.getTextSize(), notice);
        }
    }

    void cancel() {
        removeCallbacks(hold);
        if (pinching) saveCrop();
        touching = dragging = pinching = false;
        game.cancelPointer();
        arm(false);
    }
    private void rightClick() {
        if (!touching || dragging || pinching) return;
        touching = false;
        if (hasFrame() && game.click(viewport.x(downX), viewport.y(downY), true)) {
            arm(false);
            performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
        }
    }
    private void pinch(MotionEvent event, boolean first) {
        float midX = (event.getX(0) + event.getX(1)) * .5f;
        float midY = (event.getY(0) + event.getY(1)) * .5f;
        float span = (float)Math.hypot(event.getX(1) - event.getX(0), event.getY(1) - event.getY(0));
        if (!first && distance > slop && span > slop) {
            viewport.transform(pinchX, pinchY, midX, midY, span / distance);
            invalidate();
        }
        distance = span;
        pinchX = midX;
        pinchY = midY;
    }
    @Override public boolean onTouchEvent(MotionEvent event) {
        lastTouch = SystemClock.uptimeMillis();
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_CANCEL || !hasFrame() || !game.canPoint()) {
            cancel();
            return true;
        }
        float x = event.getX(), y = event.getY();
        switch (action) {
            case MotionEvent.ACTION_DOWN:
                downX = x;
                downY = y;
                touching = viewport.contains(x, y);
                if (touching) postDelayed(hold, ViewConfiguration.getLongPressTimeout());
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
                cancel();
                if (event.getPointerCount() == 2) {
                    pinching = true;
                    pinch(event, true);
                }
                break;
            case MotionEvent.ACTION_POINTER_UP:
                if (pinching) {
                    pinching = false;
                    saveCrop();
                }
                break;
            case MotionEvent.ACTION_MOVE:
                if (pinching && event.getPointerCount() == 2) {
                    pinch(event, false);
                    break;
                }
                if (!touching) break;
                if (!viewport.contains(x, y)) { cancel(); break; }
                if (!dragging && Math.hypot(x - downX, y - downY) > slop) {
                    removeCallbacks(hold);
                    if (armed) { touching = false; break; }
                    dragging = game.beginDrag(viewport.x(downX), viewport.y(downY));
                    if (!dragging) { touching = false; break; }
                }
                if (dragging) game.drag(viewport.x(x), viewport.y(y), false);
                break;
            case MotionEvent.ACTION_UP:
                removeCallbacks(hold);
                if (!touching) break; // A pinch or long press already consumed this gesture.
                if (!viewport.contains(x, y)) { cancel(); break; }
                if (dragging) game.drag(viewport.x(x), viewport.y(y), true);
                else if (game.click(viewport.x(downX), viewport.y(downY), armed)) {
                    arm(false);
                    performClick();
                }
                touching = dragging = false;
                break;
        }
        return true;
    }
    @Override public boolean performClick() { super.performClick(); return true; }
}
