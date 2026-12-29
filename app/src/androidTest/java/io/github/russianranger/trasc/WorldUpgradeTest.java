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

/** Runs against 0.15.0, then against the upgraded package in the same Android sandbox. */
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

    private static void checkIndependentProfile(RuntimeManager runtime,Context context,String id) throws Exception {
        runtime.switchProfile("world1",id);
        try {
            JSONObject args=new JSONObject().put("__profile",id);
            String old="backups/database-20261222-142610-14fa.sql.gz";
            Path root=runtime.work.toPath(), player=root.resolve("database/mysql/characters");
            Files.createDirectories(player.getParent());
            Files.write(player,new byte[]{12,34});
            Files.createDirectories(root.resolve("backups"));
            Files.write(root.resolve(old),new byte[]{55,66});
            JSONObject review=runtime.worldStorage("world_storage_scan",args);
            require(review.getJSONArray("items").length()==1,"Expected one backup for "+id);
            args.put("confirmed",true).put("token",review.getString("token")).put("paths",new org.json.JSONArray().put(old));
            runtime.worldStorage("world_storage_delete",args);
            require(!Files.exists(root.resolve(old))&&Files.exists(player),"Backup cleanup touched live profile");
            android.content.SharedPreferences receipts=context.getSharedPreferences("session-restoration",Context.MODE_PRIVATE);
            android.content.SharedPreferences controls=context.getSharedPreferences("client-controls",Context.MODE_PRIVATE);
            String key=id+".clear-test",sibling="world1.clear-test";
            JSONObject rows=new JSONObject().put(id,new JSONObject().put("state","verified"));
            if(id.equals("traditional"))rows.put("world1",new JSONObject().put("state","retained"));
            JSONObject last=new JSONObject().put("selected",id).put("profiles",rows);
            require(receipts.edit().putString("last_restore",last.toString()).commit(),"Seed restore receipt");
            require(controls.edit().putInt(key,1).putInt(sibling,2).commit(),"Seed profiles");
            args=new JSONObject().put("__profile",id);
            try(WorldProfiles.Lease lease=runtime.profiles.enter(id)){
                runtime.profiles.beginSessionMaintenance();
                try{
                    review=runtime.profileData("profile_clear_review",args);
                    require(review.getLong("files")>0,"Empty profile review");
                    args.put("confirmed",true).put("typed","CLEAR").put("token",review.getString("token"));
                    require(runtime.profileData("profile_clear",args).getBoolean("cleared"),"Reset failed");
                    require(!Files.exists(player)&&runtime.profiles.current().equals(id),"Expected fresh profile");
                    require(!controls.contains(key)&&controls.getInt(sibling,0)==2,"Profile control isolation");
                    if(id.equals("traditional")){
                        JSONObject saved=new JSONObject(receipts.getString("last_restore","{}"));
                        require(!saved.has("selected")&&saved.getJSONObject("profiles").has("world1")&&
                            !saved.getJSONObject("profiles").has(id),"Preserve other restore results");
                    } else require(!receipts.contains("last_restore"),"Stale restore outcome");
                    controls.edit().remove(sibling).commit();
                } finally {runtime.profiles.endMaintenance();}
            }
        } finally {runtime.switchProfile(id,"world1");}
    }

    private static void checkFullRestore(RuntimeManager runtime,Context context,String version) throws Exception {
        Path tmp=Files.createTempDirectory(context.getCacheDir().toPath(),"profile-restore");
        try {
            Path root=tmp.resolve("seed/rootfs"),work=tmp.resolve("seed/work"),stage=tmp.resolve("restored");
            Files.createDirectories(root.resolve("etc"));
            Files.write(root.resolve("etc/trasc-runtime.json"),new JSONObject().put("format",1)
                .put("architecture","arm64").put("profile","custom").toString().getBytes(StandardCharsets.UTF_8));
            String previous="abcdefabcdefabcdefabcdefabcdefab";
            String key=previous+"12345678";
            JSONObject settings=new JSONObject().put("profile","custom").put("database","peq")
                .put("database_imported",true).put("db_password",key).put("root_password",key)
                .put("bot_database_epoch",previous).put("world_restore_binding","stale");
            Files.createDirectories(work.resolve("database/mysql"));
            Files.write(work.resolve("database/mysql/db.frm"),new byte[]{1,2,3});
            Files.write(work.resolve("settings.json"),settings.toString().getBytes(StandardCharsets.UTF_8));
            Path active=Files.createDirectories(work.resolve("backups/world-update")).resolve("active.json");
            Files.write(active,new JSONObject().put("database_epoch",previous).toString().getBytes(StandardCharsets.UTF_8));
            java.io.File archive=tmp.resolve("single.zip").toFile();
            SessionArchive.create(root.toFile(),work.toFile(),archive,version,s->{});
            Files.createDirectories(stage);
            SessionArchive.restore(archive,stage.toFile(),s->{});
            runtime.validateStagedWorld(stage.toFile(),"custom","custom");
            Path config=stage.resolve("work/settings.json");
            JSONObject after=new JSONObject(new String(Files.readAllBytes(config),StandardCharsets.UTF_8));
            JSONObject binding=after.getJSONObject("world_restore_binding");
            require(binding.getString("sha256").equals(RuntimeManager.sha256(active.toFile()))
                &&previous.equals(binding.getString("previous"))&&!previous.equals(binding.getString("current"))
                &&binding.getString("current").equals(after.getString("bot_database_epoch"))
                &&binding.getString("restore").equals(after.getString("setup_restore_epoch")),"Full profile restore binding");
            runtime.validateStagedWorld(stage.toFile(),"custom","world1");
            require(!new JSONObject(new String(Files.readAllBytes(config),StandardCharsets.UTF_8))
                .has("world_restore_binding"),"Named profile retained a stale binding");
            Files.write(stage.resolve("work/backups/world-update/pending.json"),new byte[]{1});
            runtime.validateStagedWorld(stage.toFile(),"custom","custom");
            require(!new JSONObject(new String(Files.readAllBytes(config),StandardCharsets.UTF_8))
                .has("world_restore_binding"),"Pending recovery accepted");
        } finally { SessionArchive.removeTree(tmp.toFile()); }
    }

    private static void verifyInitialSource(Context context) throws Exception {
        Path source=Files.createTempFile(context.getCacheDir().toPath(),"client",".zip");
        try{
            try(java.util.zip.ZipOutputStream z=new java.util.zip.ZipOutputStream(Files.newOutputStream(source))){
                for(String entry:new String[]{"game/eqgame.exe","game/test.eqg"}){
                    z.putNextEntry(new java.util.zip.ZipEntry(entry));
                    z.write(new byte[]{1,2,3});z.closeEntry();
                }
            }
            byte[] before=Files.readAllBytes(source);
            android.net.Uri uri=android.net.Uri.fromFile(source.toFile());
            InitialSource picker=new InitialSource(uri,"traditional",false);
            JSONObject result=picker.select(context.getContentResolver(),"client.zip");
            require(result.getLong("bytes")==6&&result.getInt("files")==2,"Invalid decompressed size");
            require(!result.has("uri")&&result.getLong("needed")>10L*1024*1024*1024,"Unexpected picker result");
            try {
                new InitialSource(uri,"takp",false).select(context.getContentResolver(),"client.zip");
                throw new AssertionError("Accepted the wrong game for TAKP");
            } catch(java.io.IOException correct){}
            require(Arrays.equals(before,Files.readAllBytes(source)),"Source ZIP changed");
        }finally{Files.deleteIfExists(source);}
    }

    static String run(Instrumentation runner,String phase) throws Exception {
        Context context = runner.getTargetContext();
        String version = context.getPackageManager().getPackageInfo(context.getPackageName(),0).versionName;
        RuntimeManager runtime = RuntimeManager.get(context);
        boolean seed = "seed".equals(phase);
        require(seed || "verify".equals(phase), "Supply upgrade test phase");
        require(seed ? "0.15.0-beta".equals(version) : "0.16.0-beta".equals(version), "Unexpected installed version " + version);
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
        if(!seed) {
            verifyInitialSource(context);
            InitialFolderTest.verify(context);
            checkStorage(runtime);
            checkFullRestore(runtime,context,version);
            checkIndependentProfile(runtime,context,"traditional");
            checkIndependentProfile(runtime,context,"takp");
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
        verifySwitcher(runner,context);
        return "PASS named world upgrade " + phase + " on " + version;
    }
}
