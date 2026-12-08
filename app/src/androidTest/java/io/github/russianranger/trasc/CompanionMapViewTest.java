package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import android.view.ViewGroup;
import java.util.concurrent.FutureTask;
import org.json.JSONArray;
import org.json.JSONObject;

/** Draw the real view without a running server or requiring a second physical display. */
final class CompanionMapViewTest {
    static void run(Instrumentation runner, Activity activity) throws Exception {
        FutureTask<Void> task = new FutureTask<>(() -> {
            CompanionMapView view = new CompanionMapView(activity, true);
            float dp = activity.getResources().getDisplayMetrics().density;
            JSONObject sample = new JSONObject()
                    .put("profile", "custom").put("zone", "qeynos")
                    .put("zone_name", "South Qeynos").put("map_key", "a")
                    .put("x", -10).put("y", 25).put("z", 3)
                    .put("position_source", "save").put("heading", 128)
                    .put("map", new JSONObject().put("key", "a")
                            .put("lines", new JSONArray("[[-100,-100,0,100,-100,0,0,0,0],[100,-100,0,100,100,0,0,0,255]]"))
                            .put("labels", new JSONArray("[[-80,-60,1,\"North gate\"]]")));
            view.update(sample);
            View chart = view.getChildAt(0);
            ViewGroup buttons = (ViewGroup)view.getChildAt(1);
            if (!"a".equals(view.mapKey()) || !chart.getContentDescription().toString().contains("Saved"))
                throw new AssertionError("Expected map and honest saved position label");
            sample.remove("map");
            sample.remove("heading");
            sample.put("position_source", "loc").put("age_seconds", 4);
            view.update(sample);
            if (!chart.getContentDescription().toString().contains("/loc"))
                throw new AssertionError("Missing location source");
            for (boolean dark : new boolean[]{true, false}) {
                view.setDark(dark);
                int width = Math.round((dark ? 344 : 546) * dp);
                int height = Math.round((dark ? 344 : 180) * dp);
                view.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
                view.layout(0, 0, width, height);
                if (buttons.getVisibility() != View.VISIBLE || !buttons.getChildAt(2).isEnabled())
                    throw new AssertionError("Cached geometry or centering lost");
                buttons.getChildAt(3).performClick();
                buttons.getChildAt(2).performClick();
                Bitmap frame = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
                try {
                    view.draw(new Canvas(frame));
                    int header = Math.round((chart.getHeight() < Math.round(dp * 148) ? 35 : 54) * dp);
                    int pixel = frame.getPixel(width / 2, (chart.getHeight() + header) / 2);
                    if (pixel != (dark ? 0xff55efcf : 0xffffd274))
                        throw new AssertionError("Expected a centered position marker, found " + Integer.toHexString(pixel));
                } finally {
                    frame.recycle();
                }
            }
            view.update(new JSONObject().put("profile", "custom").put("zone", "qeynos2"));
            if (!view.mapKey().isEmpty() || buttons.getVisibility() != View.GONE)
                throw new AssertionError("Stale geometry carried into another zone");
            view.update(null);
            return null;
        });
        runner.runOnMainSync(task);
        task.get();
    }
}
