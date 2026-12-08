package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Presentation;
import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Display;
import android.view.DisplayCutout;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;

import java.util.ArrayList;
import java.util.Comparator;

/**
 * One touch-only secondary window for the foreground game. All calls run
 * on the main thread. The content owns its work from attach through detach.
 */
final class CompanionDisplay implements DisplayManager.DisplayListener, AutoCloseable {
    interface Factory { View create(Context displayContext); }

    private final Activity host;
    private final Factory factory;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable refresh = this::reconcile;
    private DisplayManager manager;
    private Panel panel;
    private boolean enabled, running, resumed, closed;
    private String message = "Off";

    CompanionDisplay(Activity host, Factory factory) {
        this.host = host;
        this.factory = factory;
    }

    void setEnabled(boolean value) {
        if (enabled == value || closed) return;
        enabled = value;
        reconcile();
    }

    void setRunning(boolean value) {
        if (running == value || closed) return;
        running = value;
        reconcile();
    }

    void resume() {
        if (closed || resumed) return;
        resumed = true;
        reconcile();
    }

    void pause() {
        if (!resumed) return;
        resumed = false;
        reconcile();
    }

    void rebuild() {
        if (closed || !enabled) return;
        dismiss();
        reconcile();
    }

    boolean showing() { return panel != null && panel.isShowing(); }
    String status() { return message; }

    @Override public void close() {
        if (closed) return;
        closed = true;
        reconcile();
    }

    private void dismiss() {
        Panel previous = panel;
        panel = null;
        if (previous != null) previous.release();
    }

    private void reconcile() {
        main.removeCallbacks(refresh);
        if (closed || !enabled || !resumed || !running || host.isFinishing() || host.isDestroyed()) {
            if (manager != null) {
                manager.unregisterDisplayListener(this);
                manager = null;
            }
            dismiss();
            message = closed || !enabled ? "Off" : !running ? "Waiting for the game" : "Paused";
            return;
        }
        if (manager == null) {
            manager = host.getSystemService(DisplayManager.class);
            if (manager == null) {
                message = "Display service unavailable";
                return;
            }
            manager.registerDisplayListener(this, main);
        }

        Display primary = host.getWindow().getDecorView().getDisplay();
        if (primary == null) primary = host.getWindowManager().getDefaultDisplay();
        int primaryId = primary.getDisplayId();
        int preferred = panel == null ? -1 : panel.getDisplay().getDisplayId();
        ArrayList<Display> choices = new ArrayList<>();
        boolean unsupported = false;
        for (Display display : manager.getDisplays()) {
            int id = display.getDisplayId();
            if (id == primaryId || id == Display.DEFAULT_DISPLAY || !display.isValid()) continue;
            int state = display.getState();
            if (state != Display.STATE_ON && state != Display.STATE_UNKNOWN) continue;
            // Android refuses TYPE_PRESENTATION for a built-in display if
            // the firmware does not advertise it as a presentation target.
            if ((display.getFlags() & Display.FLAG_PRESENTATION) == 0) {
                unsupported = true;
                continue;
            }
            if (id == preferred && showing() && panel.sameLayout(display)) return;
            choices.add(display);
        }
        dismiss();
        // Keep a live screen across hotplug and rotation. Otherwise use the
        // first secondary by id, usually the built-in panel before HDMI.
        choices.sort(Comparator.comparingInt(d -> d.getDisplayId() == preferred ? -1 : d.getDisplayId()));
        message = unsupported ? "Android doesn't allow a presentation on this display" :
                "Waiting for a second display";
        for (Display target : choices) {
            Panel next = null;
            try {
                next = new Panel(host, target);
                next.setOnDismissListener(dialog -> {
                    // A dismissal callback for a replaced window can arrive late.
                    if (dialog != panel) return;
                    panel = null;
                    message = "Second display disconnected";
                    schedule();
                });
                next.show();
                // No capture, requests or polling until Android accepts the window.
                next.content.addView(factory.create(next.getContext()), new FrameLayout.LayoutParams(-1, -1));
                panel = next;
                message = "Active on " + target.getName();
                return;
            } catch (RuntimeException e) {
                // Mode switches, task moves and cable removal can race show().
                if (next != null) next.release();
                Log.w("TrascCompanion", "Unable to open display " + target.getDisplayId(), e);
                message = "Can't open the second display. Reconnect it or toggle the screen.";
            }
        }
    }

    private void schedule() {
        if (manager == null) return;
        main.removeCallbacks(refresh);
        main.post(refresh);
    }

    @Override public void onDisplayAdded(int id) { schedule(); }
    @Override public void onDisplayChanged(int id) { schedule(); }
    @Override public void onDisplayRemoved(int id) {
        if (panel != null && panel.getDisplay().getDisplayId() == id) dismiss();
        schedule();
    }

    private static final class Panel extends Presentation {
        final FrameLayout content;
        private final DisplayMetrics metrics = new DisplayMetrics();
        private final int rotation;
        private boolean started;

        Panel(Activity host, Display display) {
            super(host, display, android.R.style.Theme_Material_NoActionBar_Fullscreen);
            display.getRealMetrics(metrics);
            rotation = display.getRotation();
            setCancelable(false);
            Window window = getWindow();
            window.setBackgroundDrawable(new ColorDrawable(Color.BLACK));
            // A touch window can receive taps without ever becoming the
            // keyboard/gamepad target or knocking the game out of pointer capture.
            window.addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE |
                            WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            content = new FrameLayout(getContext());
            content.setOnApplyWindowInsetsListener((v, insets) -> {
                int left = insets.getSystemWindowInsetLeft(), top = insets.getSystemWindowInsetTop();
                int right = insets.getSystemWindowInsetRight(), bottom = insets.getSystemWindowInsetBottom();
                if (Build.VERSION.SDK_INT >= 28 && insets.getDisplayCutout() != null) {
                    DisplayCutout cutout = insets.getDisplayCutout();
                    left = Math.max(left, cutout.getSafeInsetLeft());
                    top = Math.max(top, cutout.getSafeInsetTop());
                    right = Math.max(right, cutout.getSafeInsetRight());
                    bottom = Math.max(bottom, cutout.getSafeInsetBottom());
                }
                v.setPadding(left, top, right, bottom);
                return insets;
            });
            setContentView(content);
            window.setLayout(-1, -1);
        }

        boolean sameLayout(Display display) {
            DisplayMetrics now = new DisplayMetrics();
            display.getRealMetrics(now);
            return metrics.widthPixels == now.widthPixels && metrics.heightPixels == now.heightPixels
                    && metrics.densityDpi == now.densityDpi && rotation == display.getRotation();
        }

        @Override protected void onStart() {
            super.onStart();
            started = true;
        }

        @Override protected void onStop() {
            started = false;
            super.onStop();
        }

        void release() {
            setOnDismissListener(null);
            // Dialog.show() calls onStart before WindowManager.addView. On
            // rejection dismiss() alone would leave a display listener behind.
            if (isShowing()) dismiss();
            else if (started) onStop();
        }
    }
}
