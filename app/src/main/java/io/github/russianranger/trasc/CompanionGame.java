package io.github.russianranger.trasc;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.view.PixelCopy;
import android.view.SurfaceView;

import java.util.function.Consumer;

/** Read-only frame access. No additional RFB connection, stream, or framebuffer scaling. */
abstract class CompanionGame extends CompanionControl {
    final String profile;
    final String family;
    private final Handler main = new Handler(Looper.getMainLooper());

    CompanionGame(String profile, DisplayInput input) {
        this(profile,profile,input);
    }
    CompanionGame(String profile,String family,DisplayInput input) {
        super(input);
        this.family=family;
        this.profile = profile;
    }
    @Override void after(int milliseconds, Runnable callback) { main.postDelayed(callback, milliseconds); }
    /** Called only on the panel worker. Never simulate a sequence of inventory clicks. */
    String move(org.json.JSONObject request) throws Exception {
        return "Move is unavailable for this game.";
    }
    abstract int width();
    abstract int height();
    abstract void capture(Bitmap image, Consumer<Boolean> callback);

    void copySurface(SurfaceView surface, Bitmap image, Consumer<Boolean> callback) {
        if (surface == null || !surface.getHolder().getSurface().isValid()) {
            callback.accept(false);
            return;
        }
        try {
            PixelCopy.request(surface, image, result -> callback.accept(result == PixelCopy.SUCCESS), main);
        } catch (IllegalArgumentException | IllegalStateException unavailable) {
            // A surface can be destroyed between the isValid check and request.
            callback.accept(false);
        }
    }
    static boolean copyBitmap(Bitmap frame, Bitmap image) {
        if (frame == null || frame.getWidth() != image.getWidth() || frame.getHeight() != image.getHeight())
            return false;
        new Canvas(image).drawBitmap(frame, null, new Rect(0, 0, image.getWidth(), image.getHeight()), null);
        return true;
    }
}
