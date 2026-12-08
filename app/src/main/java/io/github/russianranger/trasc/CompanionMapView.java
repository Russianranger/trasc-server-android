package io.github.russianranger.trasc;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.TextPaint;
import android.text.TextUtils;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.view.ViewConfiguration;
import android.widget.Button;
import android.widget.LinearLayout;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Arrays;
import java.util.Locale;

/** Local client map files and the last reported position, independent of the primary game surface. */
final class CompanionMapView extends LinearLayout {
    private final float dp;
    private final CompanionMapProjection projection = new CompanionMapProjection();
    private final Chart chart;
    private final LinearLayout controls;
    private final Button center;
    private boolean dark, partial;
    private String key = "", identity = "", title = "", source = "", coordinates = "";
    private String hint = "Enter the world to see a zone map.";
    private float heading;
    private int background, rail, ink, trim, grid, marker;
    private int[] colors;
    private final float[][] groups = new float[4][];
    private final int[] sizes = new int[groups.length];
    private final Label[] labels = new Label[800];
    private int labelCount;

    CompanionMapView(Context context, boolean dark) {
        super(context);
        dp = getResources().getDisplayMetrics().density;
        setOrientation(VERTICAL);
        chart = new Chart(context);
        addView(chart, new LayoutParams(LayoutParams.MATCH_PARENT, 0, 1));
        controls = new LinearLayout(context);
        controls.setPadding(px(4), px(3), px(4), px(3));
        addView(controls, new LayoutParams(LayoutParams.MATCH_PARENT, px(52)));
        button("−", "Zoom out", 1, () -> zoom(1 / 1.6f));
        button("Fit", "Fit whole zone", 1.3f, () -> { projection.fit(); chart.invalidate(); });
        center = button("Center", "Center on last reported position", 1.75f, this::recenter);
        button("+", "Zoom in", 1, () -> zoom(1.6f));
        controls.setVisibility(GONE);
        setDark(dark);
    }

    private int px(int n) { return Math.round(dp * n); }

    private Button button(String text, String description, float weight, Runnable action) {
        Button button = new Button(getContext());
        button.setText(text);
        button.setContentDescription(description);
        button.setAllCaps(false);
        button.setSingleLine();
        button.setFocusable(false);
        button.setTextSize(text.length() == 1 ? 24 : 15);
        button.setTypeface(Typeface.DEFAULT_BOLD);
        button.setPadding(0, 0, 0, 0);
        button.setMinWidth(0);
        button.setOnClickListener(v -> action.run());
        LayoutParams params = new LayoutParams(0, LayoutParams.MATCH_PARENT, weight);
        params.setMargins(px(2), 0, px(2), 0);
        controls.addView(button, params);
        return button;
    }

    public void setDark(boolean value) {
        dark = value;
        background = dark ? 0xff0b1819 : 0xff181f29;
        rail = dark ? 0xff142625 : 0xff2c3441;
        ink = dark ? 0xfff7ecd5 : 0xfff2f5fd;
        trim = dark ? 0xffe5bc73 : 0xffaad6ff;
        grid = dark ? 0xff203332 : 0xff293442;
        marker = dark ? 0xff55efcf : 0xffffd274;
        colors = dark ? new int[]{0xffa6b6a8, 0xffde946d, 0xff94bd77, 0xff6caccb}
                      : new int[]{0xffbac4d0, 0xffe69988, 0xff86c7a6, 0xff79b7e9};
        controls.setBackgroundColor(rail);
        for (int i = 0; i < controls.getChildCount(); i++) {
            Button button = (Button)controls.getChildAt(i);
            int[] tones = dark ? new int[]{0xff30443e, 0xff192926}
                               : new int[]{0xff515e70, 0xff303846};
            GradientDrawable face = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, tones);
            face.setCornerRadius(dp * 5);
            face.setStroke(Math.max(1, px(1)), dark ? 0xff8f744b : 0xff8095ad);
            button.setBackground(new RippleDrawable(ColorStateList.valueOf(0x44ffffff), face, null));
            button.setTextColor(button == center ? trim : ink);
        }
        chart.invalidate();
    }

    public String mapKey() { return key; }
    public void recenter() { projection.recenter(); chart.invalidate(); }
    private void zoom(float factor) { projection.zoom(factor, 0, 0, false); chart.invalidate(); }

    public void update(JSONObject data) {
        String zone = data == null ? "" : data.optString("zone", "");
        String profileZone = zone.isEmpty() ? "" : data.optString("profile") + "/" + zone;
        String token = data == null ? "" : data.optString("map_key", "");
        JSONObject map = data == null ? null : data.optJSONObject("map");
        if (map != null) token = map.optString("key", token);
        if (!identity.equals(profileZone) || (map != null && token.isEmpty()) || (!token.isEmpty() && !key.equals(token)) ||
                (data != null && data.has("map_detail") && token.isEmpty())) {
            projection.clear();
            Arrays.fill(groups, null);
            Arrays.fill(sizes, 0);
            Arrays.fill(labels, null);
            labelCount = 0;
            partial = false;
            key = "";
            identity = profileZone;
        }
        if (map != null && !zone.isEmpty() && (token.isEmpty() || !key.equals(token))) {
            decode(map);
            key = token;
        }
        title = zone.isEmpty() ? "" : data.optString("zone_name", zone);
        if (title.isEmpty()) title = zone;
        hint = data == null ? "Waiting for the local server." :
                data.optString("map_detail", data.optString("detail", ""));
        if (hint.isEmpty()) hint = zone.isEmpty() ? "Enter the world to see your map." :
                "Add " + zone + ".txt to the game client’s maps folder.";
        float x = number(data, "x"), y = number(data, "y"), z = number(data, "z");
        projection.position(x, y);
        heading = number(data, "heading");
        if (projection.hasPlayer()) {
            boolean location = "loc".equals(data.optString("position_source"));
            int age = data.optInt("age_seconds", -1);
            source = location ? "/loc" : "Saved";
            if (age >= 0) source += " · " + (age < 60 ? age + "s" : age < 3600 ? age / 60 + "m" : age / 3600 + "h") + " ago";
            // EQ's /loc prints north/south (Y) before west/east (X).
            coordinates = String.format(Locale.US, "Y %.0f   X %.0f", y, x);
            if (Float.isFinite(z)) coordinates += String.format(Locale.US, "   Z %.0f", z);
        } else {
            source = "";
            coordinates = "Position pending";
        }
        if (partial) coordinates += "   ·   Partial map";
        center.setEnabled(projection.hasPlayer());
        center.setAlpha(projection.hasPlayer() ? 1f : .5f);
        controls.setVisibility(projection.hasChart() ? VISIBLE : GONE);
        chart.setContentDescription(title.isEmpty() ? hint : title + ", " + coordinates + ", " + source);
        chart.invalidate();
    }

    private static float number(JSONObject object, String field) {
        return object == null ? Float.NaN : (float)object.optDouble(field, Double.NaN);
    }

    private static float coord(JSONArray row, int index) {
        return (float)row.optDouble(index, Double.NaN);
    }

    private static int tone(JSONArray row) {
        int r = row.optInt(6), g = row.optInt(7), b = row.optInt(8);
        if (Math.max(r, Math.max(g, b)) - Math.min(r, Math.min(g, b)) < 45) return 0;
        return r >= g && r >= b ? 1 : g >= b ? 2 : 3;
    }

    private void decode(JSONObject map) {
        JSONArray lines = map.optJSONArray("lines"), points = map.optJSONArray("labels");
        partial = map.optBoolean("truncated");
        for (int i = 0; lines != null && i < Math.min(lines.length(), 18000); i++) {
            JSONArray line = lines.optJSONArray(i);
            if (line == null) continue;
            float x1 = coord(line, 0), y1 = coord(line, 1), x2 = coord(line, 3), y2 = coord(line, 4);
            if (!CompanionMapProjection.valid(x1, y1) || !CompanionMapProjection.valid(x2, y2)) continue;
            int color = tone(line), n = sizes[color];
            if (groups[color] == null) groups[color] = new float[256];
            if (n == groups[color].length) groups[color] = Arrays.copyOf(groups[color], n * 2);
            float[] batch = groups[color];
            batch[n] = x1;
            batch[n + 1] = y1;
            batch[n + 2] = x2;
            batch[n + 3] = y2;
            sizes[color] += 4;
            projection.add(x1, y1);
            projection.add(x2, y2);
        }
        for (int i = 0; points != null && i < Math.min(points.length(), labels.length); i++) {
            JSONArray point = points.optJSONArray(i);
            if (point == null) continue;
            float x = coord(point, 0), y = coord(point, 1);
            String text = point.optString(3, "").replace('_', ' ').trim();
            if (!CompanionMapProjection.valid(x, y) || text.isEmpty()) continue;
            labels[labelCount++] = new Label(x, y, text);
            projection.add(x, y);
        }
        projection.fit();
    }

    private static final class Label {
        final float x, y;
        final String text;
        Label(float x, float y, String text) { this.x = x; this.y = y; this.text = text; }
    }

    private final class Chart extends View {
        private final TextPaint text = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF[] occupied = new RectF[64];
        private final Path needle = new Path();
        private final ScaleGestureDetector scale;
        private final int slop;
        private float header, lastX, lastY;
        private boolean dragging;

        Chart(Context context) {
            super(context);
            for (int i = 0; i < occupied.length; i++) occupied[i] = new RectF();
            slop = ViewConfiguration.get(context).getScaledTouchSlop();
            scale = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
                @Override public boolean onScale(ScaleGestureDetector detector) {
                    projection.zoom(detector.getScaleFactor(), detector.getFocusX(), detector.getFocusY() - header, true);
                    invalidate();
                    return true;
                }
            });
            scale.setQuickScaleEnabled(false);
            needle.moveTo(0, -11 * dp);
            needle.lineTo(8 * dp, 8 * dp);
            needle.lineTo(0, 5 * dp);
            needle.lineTo(-8 * dp, 8 * dp);
            needle.close();
            brush.setStrokeJoin(Paint.Join.ROUND);
        }

        @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
            header = h < px(148) ? px(35) : px(54);
            projection.resize(w, h - header, 24 * dp);
        }

        @Override public boolean onTouchEvent(MotionEvent event) {
            if (!projection.hasChart()) return false;
            scale.onTouchEvent(event);
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_UP) {
                getParent().requestDisallowInterceptTouchEvent(true);
                int pointer = action == MotionEvent.ACTION_POINTER_UP && event.getActionIndex() == 0 ? 1 : 0;
                lastX = event.getX(pointer);
                lastY = event.getY(pointer);
                dragging = false;
            } else if (action == MotionEvent.ACTION_MOVE && event.getPointerCount() == 1) {
                float dx = event.getX() - lastX, dy = event.getY() - lastY;
                if (dragging || dx * dx + dy * dy > slop * slop) {
                    dragging = true;
                    projection.pan(dx, dy);
                    lastX = event.getX();
                    lastY = event.getY();
                    invalidate();
                }
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                dragging = false;
                getParent().requestDisallowInterceptTouchEvent(false);
            }
            return true;
        }

        private void type(float size, int color, Typeface font) {
            text.setTypeface(font);
            text.setTextSize(size * dp);
            text.setColor(color);
        }

        private String elide(String value, float width) {
            return TextUtils.ellipsize(value, text, Math.max(0, width), TextUtils.TruncateAt.END).toString();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight() - header;
            canvas.drawColor(background);
            if (h < 1) return;
            brush.setColor(rail);
            canvas.drawRect(0, 0, w, header, brush);
            brush.setColor(trim);
            brush.setStrokeWidth(dp);
            canvas.drawLine(0, header, w, header, brush);
            type(12f, trim, Typeface.DEFAULT_BOLD);
            float sourceWidth = source.isEmpty() ? 0 : text.measureText(source) + 12 * dp;
            canvas.drawText(source, w - sourceWidth, 22 * dp, text);
            type(17f, ink, Typeface.SERIF);
            canvas.drawText(elide(title.isEmpty() ? "Zone map" : title, w - sourceWidth - 24 * dp), 12 * dp, 23 * dp, text);
            if (header > 40 * dp) {
                type(12f, trim, Typeface.DEFAULT);
                canvas.drawText(elide(title.isEmpty() ? "No zone selected" : coordinates, w - 24 * dp), 12 * dp, 43 * dp, text);
            }
            canvas.save();
            canvas.translate(0, header);
            canvas.clipRect(0, 0, w, h);
            if (projection.hasChart()) drawChart(canvas, w, h);
            else drawEmpty(canvas, w, h);
            canvas.restore();
        }

        private void drawEmpty(Canvas canvas, float w, float h) {
            float y = Math.max(16 * dp, h * .5f - 14 * dp);
            text.setTextAlign(Paint.Align.CENTER);
            type(18, ink, Typeface.SERIF);
            canvas.drawText(title.isEmpty() ? "Waiting for your character" : "Map unavailable", w * .5f, y, text);
            type(14, trim, Typeface.DEFAULT);
            String rest = hint;
            for (int i = 0; i < 3 && !rest.isEmpty(); i++) {
                y += 20 * dp;
                int end = text.breakText(rest, true, Math.max(1f, w - 30 * dp), null);
                if (end < rest.length() && end > 0 && rest.lastIndexOf(' ', end) > 0) end = rest.lastIndexOf(' ', end);
                String line = i == 2 ? elide(rest, w - 30 * dp) : rest.substring(0, end);
                canvas.drawText(line, w * .5f, y, text);
                rest = rest.substring(end).trim();
            }
            text.setTextAlign(Paint.Align.LEFT);
        }

        private void drawChart(Canvas canvas, float w, float h) {
            float ratio = projection.scale();
            float target = 56 * dp / ratio;
            float base = (float)Math.pow(10, Math.floor(Math.log10(target)));
            float spacing = base * (target / base < 2 ? 2 : target / base < 5 ? 5 : 10) * ratio;
            float ox = projection.x(0), oy = projection.y(0);
            brush.setColor(grid);
            brush.setStrokeWidth(Math.max(1, dp * .55f));
            for (float x = ox % spacing; x < w; x += spacing) canvas.drawLine(x, 0, x, h, brush);
            for (float y = oy % spacing; y < h; y += spacing) canvas.drawLine(0, y, w, y, brush);
            canvas.save();
            canvas.translate(ox, oy);
            canvas.scale(ratio, ratio);
            brush.setStrokeWidth(1.15f * dp / ratio);
            for (int i = 0; i < groups.length; i++) {
                if (sizes[i] == 0) continue;
                brush.setColor(colors[i]);
                canvas.drawLines(groups[i], 0, sizes[i], brush);
            }
            canvas.restore();
            float mx = projection.markerX(), my = projection.markerY();
            int count = 0;
            RectF compass = occupied[count++];
            compass.set(w - 46 * dp, 0, w, 55 * dp);
            if (projection.hasPlayer()) occupied[count++].set(mx - px(16), my - px(16), mx + px(16), my + px(16));
            type(12.5f, ink, Typeface.DEFAULT_BOLD);
            for (int i = 0; i < labelCount && count < occupied.length; i++) {
                Label label = labels[i];
                float x = projection.x(label.x), y = projection.y(label.y);
                if (x < 0 || y < 0 || x > w || y > h) continue;
                String value = elide(label.text, Math.min(150 * dp, w - 20 * dp));
                float len = text.measureText(value);
                float left = Math.max(6 * dp, Math.min(w - len - 6 * dp, x - len * .5f));
                float top = y < 23 * dp ? y + 4 * dp : y - 22 * dp;
                RectF area = occupied[count];
                area.set(left - 5 * dp, top, left + len + 5 * dp, top + 18 * dp);
                boolean overlap = false;
                for (int j = 0; j < count; j++) if (RectF.intersects(occupied[j], area)) { overlap = true; break; }
                if (overlap) continue;
                count++;
                brush.setColor(trim);
                canvas.drawCircle(x, y, 2.2f * dp, brush);
                brush.setColor(background);
                brush.setAlpha(222);
                canvas.drawRoundRect(area, dp * 3, dp * 3, brush);
                canvas.drawText(value, left, top + 13 * dp, text);
            }
            drawNeedle(canvas, w - 23 * dp, 31 * dp, 0, trim, .78f);
            type(11, trim, Typeface.SERIF);
            canvas.drawText("N", w - 27 * dp, 14 * dp, text);
            if (projection.hasPlayer()) drawNeedle(canvas, mx, my, heading, marker, 1);
        }

        private void drawNeedle(Canvas canvas, float x, float y, float heading, int color, float size) {
            canvas.save();
            canvas.translate(x, y);
            canvas.scale(size, size);
            brush.setColor(background);
            canvas.drawCircle(0, 0, dp * 15, brush);
            brush.setColor(color);
            brush.setStrokeWidth(dp);
            brush.setStyle(Paint.Style.STROKE);
            canvas.drawCircle(0, 0, dp * 14, brush);
            brush.setStyle(Paint.Style.FILL);
            if (Float.isFinite(heading)) {
                canvas.rotate(CompanionMapProjection.rotation(heading));
                canvas.drawPath(needle, brush);
            } else canvas.drawCircle(0, 0, dp * 6, brush);
            canvas.restore();
        }
    }
}
