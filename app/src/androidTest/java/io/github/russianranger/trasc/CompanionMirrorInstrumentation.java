package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.SurfaceView;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;

import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** Exercise both Android capture paths and input mapping without a Wine runtime. */
final class CompanionMirrorInstrumentation {
    private final Instrumentation runner;
    private final Activity host;
    private FrameLayout container;
    private SurfaceView source;
    private CompanionGame game;
    private CompanionMirror mirror;
    private int presses, mask, lastX, lastY, captures, keys;
    private boolean nativePath;
    private static final int WIDTH = 160, HEIGHT = 96;

    private CompanionMirrorInstrumentation(Instrumentation runner, Activity host) {
        this.runner = runner;
        this.host = host;
    }
    static void check(Instrumentation runner, Activity activity) throws Exception {
        new CompanionMirrorInstrumentation(runner, activity).run();
    }
    private <T> T ui(Callable<T> action) throws Exception {
        FutureTask<T> task = new FutureTask<>(action);
        runner.runOnMainSync(task);
        return task.get();
    }
    private void await(String what, BooleanSupplier check) throws Exception {
        long stop = SystemClock.uptimeMillis() + 5000;
        do {
            if (ui(check::getAsBoolean)) return;
            SystemClock.sleep(45);
        } while (SystemClock.uptimeMillis() < stop);
        throw new AssertionError("Companion mirror timed out: " + what);
    }
    private void setup() {
        container = new FrameLayout(host);
        source = new SurfaceView(host);
        container.addView(source, new FrameLayout.LayoutParams(WIDTH, HEIGHT, Gravity.RIGHT | Gravity.TOP));
        DisplayInput input = new DisplayInput(new DisplayInput.Sink() {
            @Override public void key(int key, boolean down) { if (key == '1') keys += down ? 1 : -1; }
            @Override public void pointer(int x, int y, int buttons) {
                if (buttons != 0 && mask == 0) presses++;
                lastX = x; lastY = y; mask = buttons;
            }
        });
        input.size(WIDTH, HEIGHT);
        Bitmap rfb = Bitmap.createBitmap(WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        rfb.eraseColor(Color.RED);
        game = new CompanionGame("instrumentation", input) {
            @Override boolean ready() { return true; }
            @Override int width() { return WIDTH; }
            @Override int height() { return HEIGHT; }
            @Override void capture(Bitmap image, Consumer<Boolean> callback) {
                captures++;
                if (nativePath) copySurface(source, image, callback);
                else callback.accept(copyBitmap(rfb, image));
            }
        };
        mirror = new CompanionMirror(host, game);
        container.addView(mirror, new FrameLayout.LayoutParams(320, 192, Gravity.LEFT | Gravity.BOTTOM));
        host.addContentView(container, new FrameLayout.LayoutParams(-1, -1));
    }
    private int color() {
        if (!mirror.hasFrame()) return 0;
        Bitmap drawn = Bitmap.createBitmap(mirror.getWidth(), mirror.getHeight(), Bitmap.Config.ARGB_8888);
        mirror.draw(new Canvas(drawn));
        return drawn.getPixel(drawn.getWidth() / 2, drawn.getHeight() / 2);
    }
    private void touch(int action, float x, float y) {
        long now = SystemClock.uptimeMillis();
        MotionEvent event = MotionEvent.obtain(now, now, action, x, y, 0);
        try { mirror.dispatchTouchEvent(event); } finally { event.recycle(); }
    }
    private void run() throws Exception {
        try {
            ui(() -> { setup(); return null; });
            await("RFB bitmap", () -> Color.red(color()) > 240 && Color.green(color()) < 20);
            ui(() -> {
                mirror.toggleRightClick();
                touch(MotionEvent.ACTION_DOWN, 66, 76);
                touch(MotionEvent.ACTION_UP, 66, 76);
                if (lastX != 33 || lastY != 38 || mask != 4 || presses != 1 || mirror.rightClickArmed())
                    throw new AssertionError("Expected a single one-shot right click at 33,38");
                if (!game.tap("Digit1") || keys != 1) throw new AssertionError("Missing hotkey press");
                return null;
            });
            await("click and key releases", () -> mask == 0 && keys == 0);
            ui(() -> {
                touch(MotionEvent.ACTION_DOWN, 40, 30);
                touch(MotionEvent.ACTION_MOVE, 180, 100);
                touch(MotionEvent.ACTION_UP, 220, 140);
                return null;
            });
            await("drag and release", () -> mask == 0 && presses == 2 && lastX == 110 && lastY == 70);
            await("source surface", () -> source.getHolder().getSurface().isValid());
            ui(() -> {
                Canvas canvas = source.getHolder().lockCanvas();
                if (canvas == null) throw new AssertionError("Could not lock test surface");
                try { canvas.drawColor(Color.GREEN); } finally { source.getHolder().unlockCanvasAndPost(canvas); }
                nativePath = true;
                return null;
            });
            await("SurfaceView PixelCopy", () -> Color.green(color()) > 240 && Color.red(color()) < 20);
            ui(() -> {
                touch(MotionEvent.ACTION_DOWN, 20, 20);
                touch(MotionEvent.ACTION_MOVE, 135, 90);
                if (mask != 1) throw new AssertionError("Drag did not press");
                mirror.setVisibility(View.GONE);
                return null;
            });
            await("hidden mirror release", () -> !mirror.hasFrame() && mask == 0);
            int count = ui(() -> captures);
            SystemClock.sleep(350);
            if (!ui(() -> captures == count)) throw new AssertionError("Hidden mirror kept capturing frames");
            android.util.Log.i("TRASC", "PASS companion RFB bitmap, native PixelCopy, click, drag, keys and hide");
        } finally {
            ui(() -> {
                if (container != null && container.getParent() instanceof ViewGroup)
                    ((ViewGroup)container.getParent()).removeView(container);
                if (game != null) game.cancel();
                return null;
            });
        }
    }
}
