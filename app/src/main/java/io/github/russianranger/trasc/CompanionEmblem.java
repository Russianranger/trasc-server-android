package io.github.russianranger.trasc;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.os.Handler;
import android.os.Looper;
import android.view.View;

import java.io.File;
import java.util.IdentityHashMap;
import java.util.Objects;

/** Class medallion shared by both themes. Frame playback is active only while visible. */
final class CompanionEmblem extends View {
    private static final int INK = 0xff10161c;
    private static final int[] ENAMEL = {
            0xff87a0b6, 0xffd76048, 0xffffca66, 0xff95cdeb, 0xff86c176, 0xffd34864,
            0xff73d292, 0xffff734d, 0xffffb95a, 0xffbd90de, 0xff5ed0bc, 0xffb795ee,
            0xffff8f46, 0xffe073ed, 0xff72cfea, 0xffe2aa70, 0xffee6550
    };
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Path path = new Path();
    private final RectF icon = new RectF(-35, -69, 35, 69);
    private final Handler main = new Handler(Looper.getMainLooper());
    private Clip installed;
    private boolean checked;
    private int frame;
    private final Runnable tick = this::advance;
    private static final class Clip {
        final Bitmap[] frames;
        final int[] delays;
        Clip(CompanionStoneArt.Animation animation) {
            delays = animation.delays;
            frames = new Bitmap[delays.length];
            // Repeated and reversed sequences share the same decoded cells.
            IdentityHashMap<CompanionStoneArt.Frame, Bitmap> cells = new IdentityHashMap<>();
            for (int i = 0; i < frames.length; i++) {
                CompanionStoneArt.Frame f = animation.frames[i];
                Bitmap b = cells.get(f);
                if (b == null) {
                    b = Bitmap.createBitmap(f.pixels, f.width, f.height, Bitmap.Config.ARGB_8888);
                    cells.put(f, b);
                }
                frames[i] = b;
            }
        }
    }
    private File work;
    private Thread reading;
    private int id, light, metal, shade, edge;
    private boolean dark, visible;
    private Shader face, rim, relief;

    CompanionEmblem(Context context, boolean dark) {
        super(context);
        this.dark = dark;
        paint.setStrokeJoin(Paint.Join.ROUND);
        paint.setStrokeCap(Paint.Cap.ROUND);
        update();
    }

    static String className(int id) { return CompanionStoneArt.className(id); }

    void setClassId(int value) {
        int next = value > 0 && value < ENAMEL.length ? value : 0;
        if (next == id) return;
        id = next;
        resetAnimation();
        update();
    }

    void setDark(boolean value) {
        if (dark == value) return;
        dark = value;
        update();
    }

    void setProfileWork(File directory) {
        if (Objects.equals(work, directory)) return;
        work = directory;
        resetAnimation();
        loadIfVisible();
        invalidate();
    }

    @Override public void onVisibilityAggregated(boolean shown) {
        super.onVisibilityAggregated(shown);
        visible = shown;
        loadIfVisible();
    }

    @Override protected void onDetachedFromWindow() {
        visible = false;
        main.removeCallbacks(tick);
        cancelRead();
        super.onDetachedFromWindow();
    }

    private void cancelRead() {
        if (reading != null) reading.interrupt();
        reading = null;
    }

    boolean hasClientAnimation() { return installed != null; }

    private void resetAnimation() {
        cancelRead();
        checked = false;
        frame = 0;
        installed = null;
        main.removeCallbacks(tick);
    }

    private void advance() {
        if (!visible || id == 0) return;
        frame = (frame + 1) % (installed == null ? 32 : installed.frames.length);
        invalidate();
        schedule();
    }

    private void schedule() {
        main.removeCallbacks(tick);
        if (visible && id > 0) main.postDelayed(tick, installed == null ? 125 : installed.delays[frame]);
    }

    // No polling or per-frame disk access. Load one class on demand away from the UI.
    private void loadIfVisible() {
        schedule();
        if (!visible || id == 0 || work == null) {
            cancelRead();
            return;
        }
        if (reading != null || checked) return;
        int key = id;
        File directory = work;
        reading = new Thread(() -> {
            Thread owner = Thread.currentThread();
            CompanionStoneArt.Animation a = CompanionStoneArt.loadAnimation(directory, key);
            if (owner.isInterrupted()) return;
            Clip clip = a == null ? null : new Clip(a);
            main.post(() -> {
                if (reading != owner || key != id) return;
                reading = null;
                checked = true;
                if (clip != null) {
                    installed = clip;
                    frame = 0;
                    schedule();
                    invalidate();
                }
            });
        }, "Companion class art");
        reading.start();
    }

    private void update() {
        setContentDescription(id == 0 ? "Waiting for class" : className(id) + " emblem");
        light = dark ? 0xffffedba : 0xfff3f6ff;
        metal = dark ? 0xffd0a361 : 0xffafc0d5;
        shade = dark ? 0xff81582e : 0xff60728d;
        edge = dark ? 0xff362719 : 0xff273541;
        int[] bands = {light, metal, shade, edge, shade, light, metal};
        rim = new LinearGradient(-35, -88, 40, 90, bands, null, Shader.TileMode.CLAMP);
        relief = new LinearGradient(-38, -42, 27, 48, new int[]{metal, light, metal, shade, light},
                new float[]{0, .28f, .6f, .83f, 1}, Shader.TileMode.CLAMP);
        int tint = ENAMEL[id] & 0x00ffffff;
        face = new RadialGradient(-4, -9, 87, new int[]{tint | 0x99000000, tint | 0x33000000, 0x00000000},
                new float[]{0, .54f, 1}, Shader.TileMode.CLAMP);
        loadIfVisible();
        invalidate();
    }

    @Override protected void onDraw(Canvas c) {
        super.onDraw(c);
        int w = getWidth() - getPaddingLeft() - getPaddingRight();
        int h = getHeight() - getPaddingTop() - getPaddingBottom();
        float scale = Math.min(w, h) / 204f;
        if (scale <= 0) return;
        c.save();
        c.translate(getPaddingLeft() + w * .5f, getPaddingTop() + h * .5f);
        c.scale(scale, scale);
        disc(c, 0, 1, 98, INK);
        paint.setShader(rim);
        c.drawCircle(0, 0, 96, paint);
        paint.setShader(null);
        disc(c, 0, 0, 92, edge);
        ring(c, 0, 0, 90, 1, shade);
        disc(c, 0, 0, 80, dark ? 0xff0c1a1c : 0xff142032);
        paint.setShader(face);
        c.drawCircle(0, 0, 80, paint);
        paint.setShader(null);
        ring(c, 0, 0, 80, 2, metal);
        ring(c, 0, 0, 76, .8f, 0x617ea3ac);
        if (scale >= .5f) {
            c.save();
            for (int i = 0; i < 48; i++) {
                if (i % 6 != 0) {
                    stroke(i % 3 == 0 ? metal : shade, i % 3 == 0 ? 2 : 1);
                    c.drawLine(0, -88, 0, i % 3 == 0 ? -82 : -85, paint);
                }
                c.rotate(7.5f);
            }
            c.restore();
        }
        c.save();
        for (int i = 0; i < 8; i++) {
            float y = i % 2 == 0 ? -87 : -86;
            float r = i % 2 == 0 ? 8 : 4;
            lozenge(c, 0, y, r, r * 1.48f, metal);
            lozenge(c, 0, y, r * .64f, r, edge);
            lozenge(c, 0, y, r * .4f, r * .72f, ENAMEL[id]);
            if (i % 2 == 0) disc(c, -1, y - 2, 1.2f, light);
            c.rotate(45);
        }
        c.restore();
        if (installed != null) {
            paint.setColor(0xffffffff);
            paint.setStyle(Paint.Style.FILL);
            c.drawBitmap(installed.frames[frame], null, icon, paint);
        } else {
            c.save();
            crest(c);
            c.restore();
            if (id != 0 && visible) gleam(c);
        }
        c.restore();
    }

    // The original built-in emblem remains available without an installed texture pack.
    // An orbiting highlight picks up the color of each class's inlaid stones.
    private void gleam(Canvas c) {
        c.save();
        c.rotate(frame * 11.25f);
        for (int i = 0; i < 7; i++) {
            float r = 1.75f - i * .22f;
            disc(c, 0, -69, r, (ENAMEL[id] & 0x00ffffff) | ((220 - i * 28) << 24));
            c.rotate(-4);
        }
        c.rotate(28);
        float w = 2.5f + 1.1f * (float)Math.cos(frame * Math.PI / 4);
        lozenge(c, 0, -69, w, 1, light);
        lozenge(c, 0, -69, 1, w * 1.35f, light);
        c.restore();
    }

    private void disc(Canvas c, float x, float y, float r, int color) {
        paint.setColor(color);
        paint.setStyle(Paint.Style.FILL);
        c.drawCircle(x, y, r, paint);
    }

    private void stroke(int color, float width) {
        paint.setColor(color);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(width);
    }

    private void ring(Canvas c, float x, float y, float r, float width, int color) {
        stroke(color, width);
        c.drawCircle(x, y, r, paint);
    }

    private void points(float... xy) {
        path.rewind();
        path.moveTo(xy[0], xy[1]);
        for (int i = 2; i < xy.length; i += 2) path.lineTo(xy[i], xy[i + 1]);
    }

    private void line(Canvas c, int color, float width, float... xy) {
        points(xy);
        stroke(color, width);
        c.drawPath(path, paint);
    }

    private void lozenge(Canvas c, float x, float y, float w, float h, int color) {
        points(x, y - h, x + w, y, x, y + h, x - w, y);
        path.close();
        paint.setColor(color);
        paint.setStyle(Paint.Style.FILL);
        c.drawPath(path, paint);
    }

    private void plate(Canvas c, float... xy) {
        points(xy);
        finish(c);
    }

    private void finish(Canvas c) {
        path.close();
        stroke(INK, 5);
        c.drawPath(path, paint);
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(relief);
        c.drawPath(path, paint);
        paint.setShader(null);
        stroke(light, 1);
        c.drawPath(path, paint);
    }

    private void jewel(Canvas c, float x, float y, float r) {
        disc(c, x, y, r + 2, INK);
        disc(c, x, y, r, ENAMEL[id]);
        ring(c, x, y, r, 1.6f, light);
        disc(c, x - r * .28f, y - r * .32f, .2f * r, light);
    }

    private void crest(Canvas c) {
        switch (id) {
            case 1: // Warrior
                points(-39, -29, 0, -40, 39, -29);
                path.quadTo(38, 17, 0, 46);
                path.quadTo(-38, 17, -39, -29);
                finish(c);
                for (int k = 0; k < 2; k++) {
                    line(c, edge, 8, 10, -26, 27, -21, 22, 1, 12, 16);
                    line(c, ENAMEL[id], 4, 10, -26, 27, -21, 22, 1, 12, 16);
                    c.scale(-1, 1);
                }
                plate(c, -4,-59, 4,-59, 4,-24, 23,-19, 20,-13, 6,-15, 6,42, 0,62, -6,42, -6,-15, -20,-13, -23,-19, -4,-24);
                line(c, shade, 2, 0,-8, 0,43);
                jewel(c, 0, -19, 5);
                break;
            case 2: // Cleric
                ring(c, 0, -34, 16, 3, metal);
                line(c, metal, 3, 0,-50, 0,-17, -30,25, 0,0, 30,25, 0,-17);
                points(-35, 19);
                path.quadTo(0, 30, 35, 19);
                path.quadTo(27, 53, 0, 51);
                path.quadTo(-27, 53, -35, 19);
                finish(c);
                line(c, shade, 3, -24,30, 0,35, 24,30);
                jewel(c, 0, 37, 8);
                lozenge(c, 0, -34, 6, 24, light);
                lozenge(c, 0, -34, 19, 5, light);
                break;
            case 3: // Paladin
                for (int i = 0; i < 2; i++) {
                    points(12, -10);
                    path.quadTo(31, -23, 40, -57);
                    path.quadTo(43, -6, 21, 18);
                    finish(c);
                    line(c, shade, 2, 21,-2, 31,-19);
                    c.scale(-1, 1);
                }
                points(-27, 36, -27, 4);
                path.cubicTo(-25, -30, 25, -30, 27, 4);
                path.lineTo(27, 36);
                path.lineTo(9, 47);
                path.lineTo(0, 37);
                path.lineTo(-9, 47);
                finish(c);
                line(c, INK, 6, -20,8, 0,14, 20,8);
                line(c, INK, 4, 0,14, 0,40);
                lozenge(c, 0, -10, 6, 13, ENAMEL[id]);
                break;
            case 4: // Ranger
                c.rotate(30);
                points(-49, 19);
                path.quadTo(0, -55, 49, 19);
                path.quadTo(0, -31, -49, 19);
                finish(c);
                line(c, light, 1.8f, -49,19, 0,38, 49,19);
                plate(c, 0,-57, 12,-33, 3,-38, 3,34, 10,45, 10,54, 0,47, -10,54, -10,45, -3,34, -3,-38, -12,-33);
                jewel(c, 0, -17, 5);
                break;
            case 5: // Shadow Knight
                plate(c, 0,-60, 7,-51, 4,-30, 31,-26, 29,-16, 6,-18, 6,36, 0,63, -6,36, -6,-18, -29,-16, -31,-26, -4,-30, -7,-51);
                for (int i = 0; i < 2; i++) {
                    points(14,-20);
                    path.quadTo(59,-37, 28,14);
                    path.quadTo(37,-17, 19,-5);
                    finish(c);
                    c.scale(-1,1);
                }
                mask(c);
                break;
            case 6: // Druid
                ring(c, 0, 4, 38, 4, metal);
                line(c, light, 5, 0,55, 0,-27);
                for (int i = 0; i < 2; i++) {
                    for (int y = -12; y <= 22; y += 17) {
                        points(0,y);
                        path.quadTo(2,y-17, 25,y-20);
                        path.quadTo(20,y, 0,y);
                        finish(c);
                        line(c, shade, 1.5f, 2,y-2, 15,y-13);
                    }
                    line(c, metal, 3, 0,28, 21,42);
                    c.scale(-1,1);
                }
                lozenge(c, 0, -37, 9, 20, light);
                jewel(c, 0, -36, 5);
                break;
            case 7: // Monk
                ring(c, 0, 0, 34, 3, ENAMEL[id]);
                for (int i = 0; i < 12; i++) {
                    lozenge(c, 0, -39, 6, i % 3 == 0 ? 21 : 10, i % 3 == 0 ? light : metal);
                    c.rotate(30);
                }
                plate(c, -14,18, -22,-3, -20,-14, -12,-11, -12,-20, -3,-20, -2,-24, 8,-24,
                        9,-20, 17,-19, 19,-12, 23,-10, 20,5, 13,18);
                line(c, shade, 2, -17,-6, -6,-3, 2,-9, 17,-5);
                line(c, shade, 2, -4,-18, -4,-10);
                line(c, shade, 2, 7,-18, 7,-10);
                line(c, light, 3, -12,23, 11,23);
                break;
            case 8: // Bard
                c.rotate(19);
                points(-5,-22);
                path.cubicTo(-13,-1, -33,1, -31,26);
                path.cubicTo(-28,63, 28,63, 31,26);
                path.cubicTo(33,1, 13,-1, 5,-22);
                path.lineTo(5,-44);
                path.lineTo(11,-50);
                path.lineTo(0,-61);
                path.lineTo(-11,-50);
                path.lineTo(-5,-44);
                finish(c);
                disc(c, 0, 15, 11, edge);
                ring(c, 0, 15, 13, 1.5f, shade);
                line(c, shade, 4, -13,35, 13,35);
                for (int x = -3; x <= 3; x += 3) {
                    float wave = visible ? 1.1f * (float)Math.sin(frame * Math.PI / 4 + x) : 0;
                    line(c, light, 1.2f, x,-45, x+wave,15, x,35);
                }
                jewel(c, 0, -50, 5);
                break;
            case 9: // Rogue
                c.rotate(26);
                points(0,-62);
                path.quadTo(-7,-27, -31,1);
                path.quadTo(-13,-6, -6,14);
                path.lineTo(7,14);
                path.quadTo(22,-17, 0,-62);
                finish(c);
                line(c, shade, 2, -1,-40, -6,-10, -4,4);
                plate(c, -25,9, 25,9, 19,18, 6,16, 6,45, 11,51, 0,60, -11,51, -6,45, -6,16, -19,18);
                jewel(c, 0, 13, 6);
                for (int y = 25; y <= 43; y += 7) line(c, shade, 2, -5,y, 5,y-4);
                break;
            case 10: // Shaman
                ring(c, 0, -13, 36, 6, metal);
                ring(c, 0, -13, 31, 1.5f, light);
                c.save();
                c.translate(0,-13);
                for (int i = 0; i < 8; i++) {
                    line(c, metal, 1.6f, 0,-30, 12,12, -30,0);
                    c.rotate(45);
                }
                c.restore();
                for (int i = -1; i <= 1; i++) {
                    int x = i * 22, y = i == 0 ? 41 : 30;
                    line(c, light, 2, x,y-22, x,y);
                    plate(c, x,y-10, x+7,y+2, x,y+20, x-6,y+4);
                    line(c, shade, 1.5f, x,y-4, x,y+12);
                }
                jewel(c, 0, -13, 8);
                break;
            case 11: // Necromancer
                for (int i = 0; i < 2; i++) {
                    points(10,-23);
                    path.cubicTo(18,-55, 66,-21, 20,27);
                    path.cubicTo(34,-6, 31,-22, 17,-6);
                    finish(c);
                    c.scale(-1,1);
                }
                lozenge(c, 0, -35, 10, 25, metal);
                mask(c);
                plate(c, -13,21, 13,21, 10,35, 0,52, -10,35);
                for (int x = -5; x <= 5; x += 5) line(c, edge, 2, x,25, x,34);
                break;
            case 12: // Wizard
                points(0,22);
                path.cubicTo(-43,16, -21,-8, -26,-25);
                path.quadTo(-22,-24, -13,-13);
                path.cubicTo(-18,-33, 15,-40, 5,-61);
                path.cubicTo(37,-42, 11,-19, 22,-13);
                path.lineTo(30,-27);
                path.quadTo(40,11, 0,22);
                finish(c);
                disc(c, 0, 4, 12, ENAMEL[id]);
                lozenge(c, 0, 0, 6, 19, light);
                plate(c, -36,23, 36,23, 24,36, 5,41, 2,54, -2,54, -5,41, -24,36);
                line(c, shade, 2, -24,28, 0,32, 24,28);
                break;
            case 13: // Magician
                for (int i = 0; i < 2; i++) {
                    points(-37,-27, -26,-46, -5,-55, 17,-52, 36,-38, 35,-32, 16,-40,
                            3,-41, 13,-34, 10,-31, -9,-36, -19,-35, -31,-24);
                    finish(c);
                    line(c, shade, 2, 4,-47, 17,-45, 27,-39);
                    c.rotate(180);
                }
                if (visible) c.rotate(frame * 5.625f);
                ring(c, 0, 0, 27, 1.2f, metal);
                jewel(c, 0, 0, 22);
                lozenge(c, 3, 2, 4, 14, light);
                lozenge(c, 3, 2, 12, 3, light);
                break;
            case 14: // Enchanter
                points(-30, -13);
                path.cubicTo(-31,-61, 31,-61, 30,-13);
                path.lineTo(24,35);
                path.lineTo(10,43);
                path.lineTo(10,29);
                path.lineTo(-10,29);
                path.lineTo(-10,43);
                path.lineTo(-24,35);
                finish(c);
                line(c, edge, 6, -21,6, -8,11);
                line(c, edge, 6, 21,6, 8,11);
                line(c, edge, 3, 0,12, 0,24);
                lozenge(c, 0, -20, 25, 12, edge);
                jewel(c, 0, -20, 8);
                disc(c, 0, -20, 3, INK);
                break;
            case 15: // Beastlord
                points(0, -7);
                path.cubicTo(17,-7, 43,27, 29,39);
                path.cubicTo(19,48, 8,36, 0,36);
                path.cubicTo(-8,36, -19,48, -29,39);
                path.cubicTo(-43,27, -17,-7, 0,-7);
                finish(c);
                for (int i = 0; i < 2; i++) {
                    for (int j = 0; j < 2; j++) {
                        int x = j == 0 ? 13 : 36, y = j == 0 ? -29 : -12;
                        disc(c, x, y, 11, metal);
                        ring(c, x, y, 11, 1.5f, light);
                        lozenge(c, x, y-12, 5, 12, metal);
                    }
                    c.scale(-1,1);
                }
                line(c, shade, 4, -14,22, -5,11, 5,23, 14,12);
                break;
            case 16: // Berserker
                plate(c, -4,-54, 4,-54, 4,45, 8,50, 0,59, -8,50, -4,45);
                for (int i = 0; i < 2; i++) {
                    points(6,-30);
                    path.quadTo(25,-28, 30,-48);
                    path.quadTo(55,-15, 32,12);
                    path.quadTo(23,-11, 6,-9);
                    finish(c);
                    line(c, shade, 2, 30,-33, 35,-19, 32,-4);
                    c.scale(-1,1);
                }
                jewel(c, 0, -20, 9);
                for (int y = 27; y < 45; y += 5) line(c, edge, 2, -4,y, 4,y-3);
                break;
            default:
                ring(c, 0, 0, 35, 2, metal);
                lozenge(c, 0, 0, 9, 54, light);
                lozenge(c, 0, 0, 46, 8, metal);
                jewel(c, 0, 0, 11);
        }
    }

    private void mask(Canvas c) {
        points(0, 25, -19, 8, -22, -8);
        path.quadTo(0, -28, 22, -8);
        path.lineTo(19, 8);
        finish(c);
        for (int i = 0; i < 2; i++) {
            line(c, INK, 7, 6,3, 15,-2);
            line(c, ENAMEL[id], 3, 6,3, 15,-2);
            c.scale(-1,1);
        }
        lozenge(c, 0, 11, 3, 5, edge);
    }
}
