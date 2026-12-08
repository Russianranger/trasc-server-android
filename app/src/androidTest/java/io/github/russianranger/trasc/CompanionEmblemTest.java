package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.FutureTask;

/** Render every class in both palettes without any installed client art. */
final class CompanionEmblemTest {
    static void run(Instrumentation runner, Activity host) throws Exception {
        FutureTask<Void> render = new FutureTask<>(() -> {
            CompanionEmblem view = new CompanionEmblem(host, false);
            view.layout(0, 0, 256, 192);
            Bitmap output = Bitmap.createBitmap(256, 192, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(output);
            Set<Integer> variants = new HashSet<>();
            int[] pixels = new int[96 * 96];
            try {
                for (boolean dark : new boolean[]{false, true}) {
                    view.setDark(dark);
                    for (int id = 0; id <= 16; id++) {
                        view.setClassId(id);
                        output.eraseColor(Color.TRANSPARENT);
                        view.draw(canvas);
                        if (output.getPixel(0, 0) != 0 || Color.alpha(output.getPixel(128, 96)) != 255)
                            throw new AssertionError("Class icon clipped or empty for " + id);
                        if (id != 0 && !view.getContentDescription().toString().contains(CompanionEmblem.className(id)))
                            throw new AssertionError("Wrong class description for " + id);
                        output.getPixels(pixels, 0, 96, 80, 48, 96, 96);
                        if (!variants.add(Arrays.hashCode(pixels)))
                            throw new AssertionError("Repeated emblem for " + id + ", dark=" + dark);
                    }
                }
                view.layout(0, 0, 32, 64);
                view.setClassId(Integer.MAX_VALUE);
                output.eraseColor(Color.TRANSPARENT);
                view.draw(canvas);
                if (Color.alpha(output.getPixel(16, 32)) != 255 || output.getPixel(16, 4) != 0)
                    throw new AssertionError("Compact emblem was not centered");
            } finally {
                output.recycle();
            }
            return null;
        });
        runner.runOnMainSync(render);
        render.get();
    }
}
