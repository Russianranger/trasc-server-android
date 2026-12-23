package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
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

/** Runs against 0.13.1 or 0.13.3, then against the upgraded package in the same Android sandbox. */
final class WorldUpgradeTest {
    private WorldUpgradeTest() {}
    private static final String NAME = "Frost Keep";
    // These small fixtures exercise durable file preservation. ARM64 game execution has separate qualification.
    private static final String[][] CONTENT = {
        {"database/peq/character_data.ibd", "character_data storage sentinel: 57, Kela, 42"},
        {"backups/characters.sql", "INSERT INTO character_data (id,name,level) VALUES (57,'Kela',42);"},
        {"server/bin/zone", "zone executable storage sentinel: prior inventory moves"},
        {"client/controller.json", "{\"upgrade_test\":\"right-trigger\"}"}
    };

    private static void require(boolean ok, String why) {
        if (!ok) throw new AssertionError(why);
    }

    private static void verifySwitcher(Instrumentation runner,Context context) throws Exception {
        Activity activity = runner.startActivitySync(new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            String script = "Boolean(typeof lastNative!=='undefined' && lastNative?.profile==='world1' && "
                    + "Array.from(document.getElementById('world-profile')?.options||[]).some("
                    + "option=>option.value==='world1'&&option.textContent==='Frost Keep'))";
            long end = SystemClock.uptimeMillis()+30000;
            while (SystemClock.uptimeMillis()<end) {
                ArrayBlockingQueue<String> answer = new ArrayBlockingQueue<>(1);
                runner.runOnMainSync(()->{
                    WebView view = (WebView)((ViewGroup)activity.findViewById(android.R.id.content)).getChildAt(0);
                    view.evaluateJavascript(script, answer::offer);
                });
                if ("true".equals(answer.poll(3, TimeUnit.SECONDS))) return;
                SystemClock.sleep(100);
            }
            throw new AssertionError("Launcher did not open the saved named world in the switcher");
        } finally {
            runner.runOnMainSync(activity::finish);
        }
    }

    private static void checkStorage(RuntimeManager runtime) throws Exception {
        runtime.switchProfile("world1","custom");
        try {
            JSONObject args=new JSONObject().put("__profile","custom");
            JSONObject result=runtime.worldStorage("world_storage_scan",args);
            require(result.getLong("app_bytes")>0,"Android app size unavailable");
            require(result.getJSONArray("items").length()==2,"Expected two complete checkpoints");
            String previous="backups/world-update/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
            String old="backups/world-update/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
            args.put("confirmed",true).put("token",result.getString("token")).put("paths",new org.json.JSONArray().put(old));
            runtime.worldStorage("world_storage_delete",args);
            Path w=runtime.work.toPath();
            require(!Files.exists(w.resolve(old))&&Files.exists(w.resolve(previous+"/world/database/sample"))
                &&Files.exists(w.resolve("backups/world-update/previous.json")),"Previous world must survive cleanup");
        } finally {runtime.switchProfile("custom","world1");}
    }

    static String run(Instrumentation runner,String phase) throws Exception {
        Context context = runner.getTargetContext();
        String version = context.getPackageManager().getPackageInfo(context.getPackageName(),0).versionName;
        RuntimeManager runtime = RuntimeManager.get(context);
        boolean seed = "seed".equals(phase);
        require(seed || "verify".equals(phase), "Supply upgrade test phase");
        require(seed ? ("0.13.1-beta".equals(version) || "0.13.3-beta".equals(version)) : "0.13.4-beta".equals(version), "Unexpected installed version " + version);
        Path customFile = runtime.profiles.home("custom").toPath().resolve("work/backups/original-world.sql");
        byte[] customBytes = "Triptych upgrade baseline\n".getBytes(StandardCharsets.UTF_8);
        if(seed) {
            require(runtime.profiles.current().equals("custom"), "Seed requires a clean test install");
            Files.createDirectories(customFile.getParent());
            Files.write(customFile,customBytes);
            Path backups=customFile.getParent().resolve("world-update");
            for(String point:new String[]{"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}) {
                String manifest="{\"id\":\""+point+"\",\"profile\":\"custom\",\"format\":1,\"created\":1797914525.48,"
                    +"\"inventory\":{\"bytes\":2,\"entries\":3,\"sha256\":\""+point+point+"\"}}";
                Path dir=backups.resolve(point);
                Files.createDirectories(dir.resolve("world/database"));
                Files.write(dir.resolve("world/database/sample"),new byte[]{1,2});
                Files.write(dir.resolve("manifest.json"),manifest.getBytes(StandardCharsets.UTF_8));
                Files.write(backups.resolve("previous.json"),manifest.getBytes(StandardCharsets.UTF_8));
            }
            String id = runtime.profiles.create(NAME,"custom","rof2","","");
            require("world1".equals(id), "Unexpected named slot");
            runtime.switchProfile("custom", id);
        }
        if(!seed)checkStorage(runtime);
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
        verifySwitcher(runner,context);
        return "PASS named world upgrade " + phase + " on " + version;
    }
}
