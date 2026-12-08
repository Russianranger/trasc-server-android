package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;

import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.function.BooleanSupplier;

/** Exercises real Android Presentation windows on the otherwise single-screen test emulator. */
final class CompanionDisplayTest {
    private final Instrumentation runner;
    private final Activity host;
    private CompanionDisplay companion;
    private int attaches, detaches, clicks;
    private View live;

    static void run(Instrumentation runner, Activity host) throws Exception {
        new CompanionDisplayTest(runner, host).check();
    }

    private CompanionDisplayTest(Instrumentation runner, Activity host) {
        this.runner = runner;
        this.host = host;
    }

    private <T> T ui(Callable<T> task) throws Exception {
        FutureTask<T> future = new FutureTask<>(task);
        runner.runOnMainSync(future);
        return future.get();
    }

    private void await(String reason, BooleanSupplier check) throws Exception {
        long stop = SystemClock.uptimeMillis() + 5000;
        do {
            if (ui(check::getAsBoolean)) return;
            SystemClock.sleep(40);
        } while (SystemClock.uptimeMillis() < stop);
        throw new AssertionError(reason + " · " + ui(() -> companion.status() + " · " + attaches +
                " attached, " + detaches + " detached, game focus " + host.hasWindowFocus()));
    }

    private View content(Context context) {
        View probe = new View(context) {
            @Override protected void onAttachedToWindow() {
                super.onAttachedToWindow();
                live = this;
                attaches++;
            }

            @Override protected void onDetachedFromWindow() {
                if (live == this) live = null;
                detaches++;
                super.onDetachedFromWindow();
            }
        };
        probe.setOnClickListener(v -> clicks++);
        return probe;
    }

    private void tapCenter() {
        View root = live.getRootView();
        long now = SystemClock.uptimeMillis();
        for (int action : new int[]{MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP}) {
            MotionEvent event = MotionEvent.obtain(now, now, action, root.getWidth() / 2f, root.getHeight() / 2f, 0);
            try { root.dispatchTouchEvent(event); } finally { event.recycle(); }
        }
    }

    private boolean ready(int id) {
        if (!companion.showing() || live == null || live.getDisplay() == null ||
                live.getDisplay().getDisplayId() != id || live.getWidth() <= 0 || live.getHeight() <= 0 ||
                !host.hasWindowFocus() || live.hasWindowFocus() || attaches != detaches + 1) return false;
        WindowManager.LayoutParams attrs = (WindowManager.LayoutParams)live.getRootView().getLayoutParams();
        int mask = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
        return (attrs.flags & mask) == WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
    }

    private boolean idle() {
        return !companion.showing() && live == null && attaches == detaches;
    }

    private VirtualDisplay connect(ImageReader sink) {
        DisplayManager manager = host.getSystemService(DisplayManager.class);
        VirtualDisplay display = manager.createVirtualDisplay("TRASC test panel", 800, 480, 160,
                sink.getSurface(), DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY |
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_PRESENTATION);
        if (display == null) throw new AssertionError("Could not create test display");
        return display;
    }

    private void check() throws Exception {
        try (ImageReader sink = ImageReader.newInstance(800, 480, PixelFormat.RGBA_8888, 3)) {
            // Consume frames so a blocked virtual display cannot stall any UI work.
            sink.setOnImageAvailableListener(reader -> {
                Image image = reader.acquireLatestImage();
                if (image != null) image.close();
            }, new Handler(Looper.getMainLooper()));
            VirtualDisplay display = null;
            try {
                ui(() -> {
                    companion = new CompanionDisplay(host, this::content);
                    companion.resume();
                    companion.setRunning(true);
                    return null;
                });
                display = connect(sink);
                int id = display.getDisplay().getDisplayId();
                runner.waitForIdleSync();
                if (!ui(() -> idle() && attaches == 0)) throw new AssertionError("Opened without opt-in");
                ui(() -> { companion.setRunning(false); companion.setEnabled(true); return null; });
                if (!ui(this::idle)) throw new AssertionError("Opened without game");
                ui(() -> { companion.setRunning(true); return null; });
                await("Secondary launch or focus failed", () -> ready(id) && live.getWidth() > live.getHeight());
                ui(() -> { tapCenter(); return null; });
                await("Touch did not reach secondary content", () -> ready(id) && clicks == 1);
                display.resize(480, 800, 160);
                await("Secondary resize failed", () -> ready(id) && live.getHeight() > live.getWidth());
                View previous = ui(() -> live);
                ui(() -> { companion.rebuild(); return null; });
                await("Theme change did not replace the old view", () -> ready(id) && live != previous);
                ui(() -> { companion.pause(); return null; });
                await("Companion survived pause", this::idle);
                ui(() -> { companion.resume(); return null; });
                await("Resume failed", () -> ready(id));
                display.release();
                display = null;
                await("Hot unplug left a window or content running", this::idle);
                display = connect(sink);
                int replacement = display.getDisplay().getDisplayId();
                await("Reconnect failed", () -> ready(replacement));
                ui(() -> { companion.setRunning(false); return null; });
                await("Companion outlived game", this::idle);
                ui(() -> { companion.setRunning(true); return null; });
                await("Game restart failed", () -> ready(replacement));
                ui(() -> { companion.setEnabled(false); return null; });
                await("Companion survived opt-out", this::idle);
                ui(() -> { companion.setEnabled(true); return null; });
                await("Re-enable failed", () -> ready(replacement));
                ui(() -> {
                    companion.close();
                    companion.close();
                    companion.resume();
                    companion.setEnabled(true);
                    companion.rebuild();
                    return null;
                });
                await("A closed session reopened", this::idle);
            } finally {
                ui(() -> { if (companion != null) companion.close(); return null; });
                if (display != null) display.release();
                ui(() -> { sink.setOnImageAvailableListener(null, null); return null; });
            }
        }
    }
}
