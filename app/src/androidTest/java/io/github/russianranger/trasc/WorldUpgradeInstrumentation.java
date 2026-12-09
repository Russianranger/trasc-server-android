package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.ViewGroup;
import android.webkit.WebView;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

/** Runs against 0.10.0, then against the upgraded package in the same Android sandbox. */
public final class WorldUpgradeInstrumentation extends Instrumentation {
    private String phase;
    private static final String NAME = "Frost Keep";
    // These small fixtures exercise durable file preservation. ARM64 game execution has separate qualification.
    private static final String[][] CONTENT = {
        {"database/peq/character_data.ibd", "character_data storage sentinel: 57, Kela, 42"},
        {"backups/characters.sql", "INSERT INTO character_data (id,name,level) VALUES (57,'Kela',42);"},
        {"server/bin/zone", "zone executable storage sentinel: v0.10.0 inventory moves"},
        {"server/bin/build-info.json", "{\"inventory_bridge\":{\"format\":1,\"profile\":\"custom\"},\"fixture\":true}"},
        {"client/controller.json", "{\"upgrade_test\":\"right-trigger\"}"}
    };

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        phase = args.getString("phase");
        start();
    }

    private static void require(boolean ok, String why) {
        if (!ok) throw new AssertionError(why);
    }

    private void verifySwitcher(Context context) throws Exception {
        Activity activity = startActivitySync(new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            String script = "Boolean(typeof lastNative!=='undefined' && lastNative?.profile==='world1' && "
                    + "Array.from(document.getElementById('world-profile')?.options||[]).some("
                    + "option=>option.value==='world1'&&option.textContent==='Frost Keep'))";
            long end = SystemClock.uptimeMillis()+30000;
            while (SystemClock.uptimeMillis()<end) {
                ArrayBlockingQueue<String> answer = new ArrayBlockingQueue<>(1);
                runOnMainSync(()->{
                    WebView view = (WebView)((ViewGroup)activity.findViewById(android.R.id.content)).getChildAt(0);
                    view.evaluateJavascript(script, answer::offer);
                });
                if ("true".equals(answer.poll(3, TimeUnit.SECONDS))) return;
                SystemClock.sleep(100);
            }
            throw new AssertionError("Launcher did not open the saved named world in the switcher");
        } finally {
            runOnMainSync(activity::finish);
        }
    }

    @Override public void onStart() {
        Bundle report = new Bundle();
        try {
            Context context = getTargetContext();
            String version = context.getPackageManager().getPackageInfo(context.getPackageName(),0).versionName;
            RuntimeManager runtime = RuntimeManager.get(context);
            boolean seed = "seed".equals(phase);
            require(seed || "verify".equals(phase), "Supply upgrade test phase");
            require(seed == "0.10.0-beta".equals(version), "Unexpected installed version " + version);
            Path customFile = runtime.profiles.home("custom").toPath().resolve("work/backups/original-world.sql");
            byte[] customBytes = "Triptych upgrade baseline\n".getBytes(StandardCharsets.UTF_8);
            if(seed) {
                require(runtime.profiles.current().equals("custom"), "Seed requires a clean test install");
                Files.createDirectories(customFile.getParent());
                Files.write(customFile,customBytes);
                String id = runtime.profiles.create(NAME,"custom","rof2","","");
                require("world1".equals(id), "Unexpected named slot");
                runtime.switchProfile("custom", id);
            }
            JSONObject state = runtime.nativeState();
            require("world1".equals(state.getString("profile")) && NAME.equals(state.getString("profile_label"))
                    && "custom".equals(state.getString("profile_family")), "Active world or template changed");
            require(Arrays.equals(customBytes,Files.readAllBytes(customFile)), "Built-in Triptych world changed");
            for(String[] entry:CONTENT) {
                Path file = runtime.work.toPath().resolve(entry[0]);
                byte[] value = entry[1].getBytes(StandardCharsets.UTF_8);
                if(seed) {
                    Files.createDirectories(file.getParent());
                    Files.write(file,value);
                    if(entry[0].equals("server/bin/zone")) require(file.toFile().setExecutable(true,true),"Set zone mode");
                }
                require(Arrays.equals(value,Files.readAllBytes(file)),entry[0] + " changed");
            }
            require(Files.isExecutable(runtime.work.toPath().resolve("server/bin/zone")),"Zone executable mode changed");
            verifySwitcher(context);
            report.putString("stream","PASS named world upgrade " + phase + " on " + version);
            finish(Activity.RESULT_OK,report);
        } catch(Throwable failure) {
            report.putString("stream",android.util.Log.getStackTraceString(failure));
            finish(Activity.RESULT_CANCELED,report);
        }
    }
}
