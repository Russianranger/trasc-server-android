package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;

import org.json.JSONObject;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.function.Consumer;

/** Switch characters on a Bard-reporting server, then animate synthetic sheets on Android. */
final class CompanionClassViewTest {
    private final Instrumentation runner;
    private final Activity host;
    private CompanionClassView card;
    private CompanionOptions options;
    private CompanionEmblem emblem;
    private Path work;

    static void run(Instrumentation runner, Activity host) throws Exception {
        new CompanionClassViewTest(runner,host).check();
    }

    private CompanionClassViewTest(Instrumentation runner, Activity host) {
        this.runner = runner;
        this.host = host;
    }

    private <T> T ui(Callable<T> call) throws Exception {
        FutureTask<T> result = new FutureTask<>(call);
        runner.runOnMainSync(result);
        return result.get();
    }

    private static View find(View root, String description) {
        if (description.equals(root.getContentDescription())) return root;
        if (root instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)root;
            for (int i = 0; i < group.getChildCount(); i++) {
                View next = find(group.getChildAt(i),description);
                if (next != null) return next;
            }
        }
        return null;
    }

    private void click(String description) {
        View v = find(card,description);
        if (v == null || v.getVisibility() != View.VISIBLE || !v.performClick())
            throw new AssertionError("Missing class control " + description);
    }

    private void load(String profile, String name, String expected) throws Exception {
        card.update(new JSONObject().put("profile",profile).put("character",name).put("class_id",8).put("level",12));
        View icon = find(card,expected+" class icon");
        if (!(icon instanceof CompanionEmblem)) throw new AssertionError("Expected "+expected+" for "+name);
        emblem = (CompanionEmblem)icon;
    }

    private CompanionClassView create(String profile) {
        CompanionGame game = new CompanionGame(profile,null) {
            @Override boolean ready() { throw new AssertionError("Icon selection sent game input"); }
            @Override int width() { return 0; }
            @Override int height() { return 0; }
            @Override void capture(Bitmap image, Consumer<Boolean> done) { throw new AssertionError("Unexpected capture"); }
        };
        return new CompanionClassView(host,game,options,work.toFile(),new CompanionChrome(host,true));
    }

    private static byte[] sheet(int n) {
        ByteBuffer pixels = ByteBuffer.allocate(18+256*256*4).order(ByteOrder.LITTLE_ENDIAN);
        pixels.put(2,(byte)2).putShort(12,(short)256).putShort(14,(short)256);
        pixels.put(16,(byte)32).put(17,(byte)32);
        for (int y = 0; y < 256; y++) {
            for (int x = 0; x < 256; x++) {
                int cell = n*8 + y/128*4 + x/64;
                pixels.putInt(18+(y*256+x)*4,0xff0055aa | (cell<<16));
            }
        }
        return pixels.array();
    }

    private int sample() {
        int w = emblem.getWidth(), h = emblem.getHeight();
        if (!emblem.hasClientAnimation() || w == 0 || h == 0) return -1;
        Bitmap image = Bitmap.createBitmap(1,1,Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(image);
        c.translate(-w/2f,-h/2f);
        emblem.draw(c);
        int pixel = image.getPixel(0,0);
        image.recycle();
        if ((pixel & 0xffff) != 0x55aa) throw new AssertionError("Expected installed class animation");
        return (pixel >>> 16) & 255;
    }

    private void check() throws Exception {
        work = Files.createTempDirectory(host.getCacheDir().toPath(),"class-art");
        Path dir = Files.createDirectory(work.resolve("companion-art"));
        try {
            Files.write(dir.resolve("cleric01.tga"),sheet(0));
            Files.write(dir.resolve("cleric02.tga"),sheet(1));
            ui(() -> {
                options = new CompanionOptions(host,"class-screen-test");
                card = create("custom");
                load("custom","Soriel","Bard");
                click("Choose class icon");
                click("Select Necromancer icon");
                load("custom","Soriel","Necromancer");
                click("Choose class icon");
                load("custom","Ereld","Bard");
                if (find(card,"Select Warrior icon") != null) throw new AssertionError("Stale class picker");
                card = create("custom");
                load("custom","SORIEL","Necromancer");
                click("Choose class icon");
                click("Use server class");
                load("custom","Soriel","Bard");
                card = create("traditional");
                load("traditional","Soriel","Bard");
                if (find(card,"Choose class icon").getVisibility() != View.GONE)
                    throw new AssertionError("Picker on non-Custom server");
                card = create("custom");
                load("custom","Soriel","Bard");
                click("Choose class icon");
                click("Select Cleric icon");
                load("custom","Soriel","Cleric");
                host.addContentView(card,new FrameLayout.LayoutParams(660,600));
                return null;
            });
            int first=-1, changed=-1;
            long until = SystemClock.uptimeMillis() + 5000;
            while (SystemClock.uptimeMillis() < until) {
                int pixel = ui(this::sample);
                if (first < 0) first = pixel;
                else if (pixel >= 0 && pixel != first) { changed = pixel; break; }
                SystemClock.sleep(45);
            }
            if (changed < 0) throw new AssertionError("Installed art did not animate");
            int paused = ui(() -> { click("Choose class icon"); return sample(); });
            SystemClock.sleep(330);
            if (ui(this::sample) != paused) throw new AssertionError("Hidden animation kept running");
        } finally {
            ui(() -> {
                if (card != null && card.getParent() != null) ((ViewGroup)card.getParent()).removeView(card);
                if (options != null) options.store.edit().remove(options.prefix+"classIcon.soriel").apply();
                return null;
            });
            Files.deleteIfExists(dir.resolve("cleric01.tga"));
            Files.deleteIfExists(dir.resolve("cleric02.tga"));
            Files.deleteIfExists(dir);
            Files.deleteIfExists(work);
        }
    }
}
