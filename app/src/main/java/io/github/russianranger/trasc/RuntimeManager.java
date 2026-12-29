package io.github.russianranger.trasc;

import android.content.Context;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.*;

/** Owns the app-private runtime. No Termux paths, shell commands or root access. */
public final class RuntimeManager {
    private static RuntimeManager instance;
    public static synchronized RuntimeManager get(Context c) {
        if (instance == null) instance = new RuntimeManager(c.getApplicationContext());
        return instance;
    }
    final Context context;
    final WorldProfiles profiles;
    File home, work, rootfs;
    private String boundProfile;
    private final Map<String,ServerRuntimeArchive> runtimeArchives=new HashMap<>();
    volatile boolean archiveBusy;
    volatile boolean sessionCancelled,sessionCancellable;
    volatile long sessionBytes,sessionTotal=-1;
    volatile String sessionPhase="idle";
    volatile String status = "Install the runtime to begin.";
    volatile boolean installing;
    volatile boolean sessionBusy;
    private volatile Process process;
    private String token;
    private volatile ProfileClear.Review clearReview;
    private volatile String recoveryError;
    private volatile String sessionRecoveryError;
    void requireRecovered()throws IOException {if(sessionRecoveryError!=null)throw new IOException(sessionRecoveryError);if(recoveryError!=null)throw new IOException(recoveryError);}
    private final Timer logMaintenance=new Timer("log-retention",true);
    private final LogCatalog logCatalog=new LogCatalog();

    private RuntimeManager(Context c) {
        context=c;profiles=new WorldProfiles(c.getFilesDir());
        home=c.getFilesDir();work=new File(home,"work");rootfs=new File(home,"rootfs");
        try {AllProfileSwap.recover(c.getFilesDir());profiles.reload();applyAllPreferences();ProfileClear.recoverAll(profiles,context.getCacheDir(),this::clearPreferences);bindProfile(profiles.current());} catch(IOException e){recoveryError="Profile recovery failed: "+e.getMessage();status=recoveryError;}
        logMaintenance.schedule(new TimerTask(){@Override public void run(){
            synchronized(RuntimeManager.this){
                if(sessionBusy)return;
                try{LogRetention.prune(work);}catch(IOException e){android.util.Log.w("TRASC","Log cleanup deferred",e);}
            }
        }},1000,60000);
    }
    private void bindProfile(String id)throws IOException {
        if (!profiles.ids().contains(id)) throw new IOException("Create this world first");
        clearReview=null;boundProfile=id;home=profiles.home(id);work=new File(home,"work");rootfs=new File(home,"rootfs");
        if(sessionRecoveryError==null)recoveryError=null;token=null;process=null;
        recoverSessionSwap();
        SdClient.recover(work.toPath(),id);
        File previous=new File(home,"rootfs-previous");
        if(!rootfs.exists() && previous.isDirectory())
            Files.move(previous.toPath(),rootfs.toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE);
        for(String folder:new String[]{"incoming","logs","run"}) {
            File dir=new File(work,folder);if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Cannot prepare the selected profile");
        }
        status=profiles.displayName(id)+" · "+(installed()?"Runtime stopped":"Install the runtime to begin.");
    }
    JSONObject switchProfile(String expected,String id)throws Exception {
        requireRecovered();WorldProfiles.valid(id);profiles.beginSwitch(expected);
        try {
            ClientRuntime client=ClientRuntime.get(context);
            synchronized(client){synchronized(this){
                if(alive()||installing||archiveBusy||sessionBusy||client.alive()||client.busy)
                    throw new IOException("Stop the client and server runtime, and finish transfers before switching worlds");
                String previous=profiles.current();
                if(!previous.equals(id)){
                    client.releaseIdleResources();
                    try {
                        bindProfile(id);client.bindProfile(id);profiles.select(id);
                    } catch(Exception e){
                        try{bindProfile(previous);client.bindProfile(previous);}catch(Exception restore){recoveryError="Profile recovery requires reopening the app";e.addSuppressed(restore);}
                        throw e;
                    }
                }
                return nativeState();
            }}
        } finally {profiles.endSwitch();}
    }
    boolean installed() { return new File(rootfs,"etc/trasc-runtime.json").isFile(); }
    private JSONObject runtimeMarker(File root)throws IOException {
        File marker=new File(root,"etc/trasc-runtime.json");
        if(!Files.isRegularFile(marker.toPath(),java.nio.file.LinkOption.NOFOLLOW_LINKS)||marker.length()>8192)
            throw new IOException("Missing or invalid server runtime identity");
        try{return new JSONObject(new String(Files.readAllBytes(marker.toPath()),StandardCharsets.UTF_8));}
        catch(Exception e){throw new IOException("Invalid server runtime identity",e);}
    }
    private static boolean buildReady(String profile,JSONObject marker) {
        return ServerRuntimeIdentity.buildReady(profile,marker.optInt("format"),marker.optString("architecture"),
            marker.optString("profile"),marker.optString("runtime"),marker.optInt("build_adapter"));
    }
    boolean alive() { return process!=null && process.isAlive(); }
    synchronized void start() throws Exception {
        if(recoveryError!=null)throw new IOException(recoveryError);
        if (alive()) return;
        if (installing) throw new IOException("Runtime installation is in progress");
        if (!installed()) {status="Install the runtime to begin."; return;}
        JSONObject marker=runtimeMarker(rootfs);
        ServerRuntimeIdentity.validateSession(profiles.family(boundProfile),marker.optInt("format"),marker.optString("architecture"),
            marker.optString("profile"),marker.optString("runtime"),marker.optInt("build_adapter"));
        File nativeDir=new File(context.getApplicationInfo().nativeLibraryDir);
        File proot=new File(nativeDir,"libproot.so"), loader=new File(nativeDir,"libproot-loader.so");
        if (!proot.canExecute() || !loader.exists()) throw new IOException("This APK is missing its ARM64 runtime launcher");
        File backend=new File(home,"backend"); backend.mkdirs();
        for(String name:new String[]{"engine.py","world_checkpoint.py","world_sql.py","world_target.py","world_update.py","independent_update.py","initial_world.py","template_inputs.py","template_dependencies.py","offline_sources.py","offline_build.py","offline_exec.py","client_identity.py","companion.py","companion_items.py","companion_move.py","inventory_bridge.py","trasc_inventory_move.h","content_baseline.py","update_checklist.py","opcode_support.py","opcode_repair.py","setup_workflow.py","source_updates.py","takp_skeletons.py","bots.py","bot_socials.py","modern_bot_bridge.py","modern_bot_bridge.h","legacy_modern_bot_bridge.py","legacy_modern_bot_bridge.h","era_rules.py","era_presets.json","peq_database.py","client_ui.py","traditional_content.py","traditional_build.py","traditional_verify.py","traditional_runtime.py","takp_build.py","takp_runtime.py","takp_client.py","takp-client/bundle.json","takp-client/eqw-camera-build.json","takp-client/eqw-cursor-verification.json","takp-client/d3d8.dll","takp-client/eqgame.dll","takp-client/eqw.dll","boat_trial.py","ferry_service.py","ferry_service.lua","ferry_route.py","server_ferry.py","eq_server_ferry.h","spire.py","spire_catalog.py","log_retention.py","rule_catalog.py","managed_content.py","client_display.py","client_xauthority.py","client_settings.py","client_connection.py","client_spellbook.py","client_compatibility.py","client_launch_compatibility.py","custom_deployment.py","gameplay_rules.py","matched_release.py","matched-release.json","quest_sync.py","lon_data.py","client_spells.py","client_addons.py","client_dll.py","client_toolchain.py","pack-client-sdk.py","client_mouse.py","eq_camera_mouse.h","eq_client_loading.h","eq_fast_decimal.h","eq_spell_checksum.h","eq_display_loading.h","eq_first_person_particles.h","eq_boat_diagnostics.h","player_data.py","player_tables.py","client_compile_runner.py"})
            try(InputStream in=context.getAssets().open(name)) { copy(in,new File(backend,name)); }
        for(String name:new String[]{"takp-client/eqw-LICENSE.txt","takp-client/d3d8to9-LICENSE.txt","takp-skeleton-patcher/LICENSE"})
            try(InputStream in=context.getAssets().open(name)) { copy(in,new File(backend,name)); }
        byte[] secret=new byte[32]; new SecureRandom().nextBytes(secret); token=hex(secret);
        write(new File(work,"run/api-token"),token);
        ClientTransientPaths temporary=new ClientTransientPaths(context.getFilesDir(),boundProfile,true);
        temporary.prepare();
        File tmp=temporary.tmp;
        new File(rootfs,"tmp").mkdirs(); new File(rootfs,"work").mkdirs(); new File(rootfs,"opt/trasc").mkdirs();
        // Docker's generated hosts file is absent from exported runtime archives.
        // Repair existing installations too, before any Linux process starts.
        write(new File(rootfs,"etc/hosts"),"127.0.0.1 localhost\n::1 localhost ip6-localhost ip6-loopback\n");
        write(new File(rootfs,"etc/resolv.conf"),"nameserver 1.1.1.1\nnameserver 8.8.8.8\n");
        List<String> command=new ArrayList<>(Arrays.asList(proot.getPath(),"--kill-on-exit","-0","-r",rootfs.getPath(),
            "-b","/dev","-b","/proc","-b",work.getPath()+":/work","-b",backend.getPath()+":/opt/trasc",
            "-b",tmp.getPath()+":/tmp","-w","/work","/usr/bin/env","-i","HOME=/root","USER=root",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin","LANG=C.UTF-8","TMPDIR=/tmp",
            "PYTHONUNBUFFERED=1","/usr/bin/python3","/opt/trasc/engine.py","--token-file","/work/run/api-token","--profile",profiles.family(boundProfile)));
        if (WorldProfiles.isAdditional(boundProfile)) {
            Collections.addAll(command, "--instance", boundProfile, "--client-kind", profiles.clientKind(boundProfile));
            WorldRequirements requirements = profiles.requirements(boundProfile);
            if (requirements != null) {
                // The registry is authoritative after a restore. Replace the runtime copy before each start.
                File run = new File(work,"run");
                java.nio.file.Path temp = Files.createTempFile(run.toPath(),"template-requirements-",".json");
                try {
                    Files.write(temp,WorldTemplate.requirementsJson(requirements).toString().getBytes(StandardCharsets.UTF_8));
                    Files.move(temp,new File(run,"template-requirements.json").toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE,
                            java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                } finally { Files.deleteIfExists(temp); }
                Collections.addAll(command, "--template-requirements", "/work/run/template-requirements.json");
            }
            String repo = profiles.repo(boundProfile), ref = profiles.ref(boundProfile);
            if (!repo.isEmpty()) Collections.addAll(command, "--source-repo", repo);
            if (!ref.isEmpty()) Collections.addAll(command, "--source-ref", ref);
        }
        ProcessBuilder pb=new ProcessBuilder(command);
        pb.environment().put("PROOT_LOADER",loader.getPath());
        pb.environment().put("PROOT_TMP_DIR",tmp.getPath());
        pb.environment().put("PROOT_NO_SECCOMP","1");
        LogRetention.rotate(new File(work,"logs/runtime.log"));
        pb.redirectErrorStream(true); pb.redirectOutput(ProcessBuilder.Redirect.appendTo(new File(work,"logs/runtime.log")));
        process=pb.start(); status="Starting local control service…";
        for(int i=0;i<60;i++) {
            if(!alive()) throw new IOException("Runtime exited. Open Runtime log for the cause.");
            try { request("state",new JSONObject()); status="Runtime ready"; return; }
            catch(IOException e) {Thread.sleep(500);}
        }
        throw new IOException("Runtime did not become ready. Open Runtime log.");
    }
    JSONObject request(String op, JSONObject args) throws Exception {
        return request(op,args,120000);
    }
    JSONObject request(String op, JSONObject args,int timeout) throws Exception {
        if(token==null) throw new IOException("Open the runtime first");
        String id = boundProfile, family = profiles.family(id);
        if (args.has("__profile") && !id.equals(args.optString("__profile")))
            throw new IOException("The active world changed. Reopen the screen and retry.");
        JSONObject backendArgs = new JSONObject(args.toString());
        backendArgs.put("__profile", family);
        if ("companion_move".equals(op)) {
            if (!id.equals(backendArgs.optString("profile")))
                throw new IOException("Select the item again in the active world");
            backendArgs.put("profile", family);
        }
        HttpURLConnection c=(HttpURLConnection)new URL("http://127.0.0.1:18775/").openConnection();
        c.setConnectTimeout(2500); c.setReadTimeout(timeout); c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("Authorization","Bearer "+token); c.setRequestProperty("Content-Type","application/json");
        byte[] body=new JSONObject().put("operation",op).put("args",backendArgs).toString().getBytes(StandardCharsets.UTF_8);
        c.setFixedLengthStreamingMode(body.length);
        try {
            try(OutputStream out=c.getOutputStream()){out.write(body);}
            if(c.getResponseCode()!=200) throw new IOException("Local control service returned "+c.getResponseCode());
            try(InputStream in=c.getInputStream()){
                JSONObject response = new JSONObject(readText(in,4*1024*1024));
                translateReceipt(response.optJSONObject("result"), id, family);
                return response;
            }
        } finally {c.disconnect();}
    }
    // The Python build recipes and on-disk ledgers use their server family. The app's
    // stale-action guards instead compare the selected world, including for job results.
    private static void translateReceipt(JSONObject value, String id, String family) throws Exception {
        if (value == null || id.equals(family)) return;
        if (family.equals(value.optString("profile"))) {
            value.put("profile", id);
            value.put("profile_family", family);
        }
        for (String child : new String[]{"setup", "plan", "preview", "result"})
            translateReceipt(value.optJSONObject(child), id, family);
        org.json.JSONArray jobs = value.optJSONArray("jobs");
        if (jobs != null) {
            for (int i=0; i<jobs.length(); i++) {
                JSONObject job = jobs.optJSONObject(i);
                if (job != null) translateReceipt(job.optJSONObject("result"), id, family);
            }
        }
    }
    synchronized void stop() throws Exception {
        if(!alive()) {status="Runtime stopped"; return;}
        captureFerryDiagnostics();
        status="Saving server state and stopping database…";
        try {request("exit",new JSONObject());} catch(Exception ignored) {}
        Process p=process;
        if(!p.waitFor(180,java.util.concurrent.TimeUnit.SECONDS)) {
            p.destroy(); status="Runtime forced to stop after shutdown timeout. Check logs before restarting.";
            throw new IOException(status);
        } else status="Runtime stopped";
        process=null;
    }
    // A hint for the stopped-runtime UI only. The worker checks the live
    // profile, source token and every protected path before accepting setup.
    JSONObject initialHint() throws Exception {
        JSONObject hint=new JSONObject();
        if(WorldProfiles.isAdditional(profiles.current()))return hint.put("state","unsupported");
        File marker=new File(work,"initial-build.json");
        if(marker.isFile()){
            try(InputStream stream=new FileInputStream(marker)){
                JSONObject saved=new JSONObject(readText(stream,4*1024*1024));
                boolean complete="complete".equals(saved.optString("state"));
                return hint.put("state",complete?"complete":"resume")
                    .put("phase",saved.optString("phase")).put("compile",saved.optBoolean("compile"))
                    .put("message",saved.optString("message"));
            } catch(Exception damaged){return hint.put("state","blocked");}
        }
        if(new File(work,"incoming/initial-client/input.json").isFile())return hint.put("state","staged");
        boolean present=new File(work,"client/current/trasc-client.json").exists()
            ||new File(work,"server/bin/world").exists()||new File(work,"eqemu_config.json").exists();
        return hint.put("state",present?"existing":"empty");
    }

    JSONObject nativeState() throws Exception {
        android.content.SharedPreferences restoration=context.getSharedPreferences("session-restoration",Context.MODE_PRIVATE);
        JSONObject launcher=new JSONObject(restoration.getString("launcher_preferences","{}"));
        JSONObject marker;
        try{marker=runtimeMarker(rootfs);}catch(IOException e){marker=new JSONObject();}
        return new JSONObject().put("installed",installed()).put("alive",alive()).put("installing",installing)
            .put("lon_input",SafLonImport.state()).put("session_busy",sessionBusy).put("session_cancellable",sessionBusy&&sessionCancellable)
            .put("session_phase",sessionPhase).put("session_bytes",sessionBytes).put("session_total",sessionTotal)
            .put("restored_activation",restoration.getString("activation",null)).put("launcher_preferences",launcher)
            .put("last_restore",lastRestore(restoration))
            .put("client_storage",SdStorage.status(this)).put("initial",initialHint()).put("setup_profiles",setupSnapshots()).put("status",status).put("free_bytes",home.getUsableSpace()).put("abi",android.os.Build.SUPPORTED_ABIS[0])
            .put("app_version",BuildConfig.VERSION_NAME)
            .put("profile",profiles.current()).put("profile_label",profiles.displayName(profiles.current()))
            .put("profile_family",profiles.activeFamily()).put("profile_client",profiles.clientKind(profiles.current()))
            .put("world_profiles",worldCatalog())
            .put("runtime_build_ready",buildReady(profiles.activeFamily(),marker))
            .put("runtime_archive",runtimeArchiveState(marker))
            .put("runtime_version",marker.optString("runtime"))
            .put("runtime_profile",marker.optString("profile","legacy"));
    }
    private JSONObject lastRestore(android.content.SharedPreferences preferences) {
        try{return new JSONObject(preferences.getString("last_restore","{}"));}
        catch(Exception invalid){return new JSONObject();}
    }
    /** Keep only the last outcome, outside every guest. Never copy SQL, settings, raw errors
     * or the worker's detailed verification payload into device preferences. */
    private JSONObject saveRestoreResult(SessionArchive.RestorePlan plan,JSONObject results,String recovery){
        JSONObject receipt=new JSONObject();
        try {
            JSONObject profiles=new JSONObject();
            receipt.put("at",System.currentTimeMillis()).put("all",plan.all).put("selected",plan.selected).put("profiles",profiles);
            if(recovery!=null)receipt.put("recovery",recovery);
            for(String id:plan.worlds) {
                String work=plan.effects.get(id+"/work"),runtime=plan.effects.get(id+"/rootfs");
                JSONObject row=new JSONObject().put("name",plan.name(id)).put("work",work).put("runtime",runtime);
                profiles.put(id,row);
                if("keep".equals(work)){
                    row.put("state","keep".equals(runtime)?"retained":"runtime_only");
                    continue;
                }
                JSONObject result=results.optJSONObject(id);
                org.json.JSONArray checks=result==null?null:result.optJSONArray("rows");
                if(checks==null){
                    row.put("state",result==null?"unchecked":"not_configured".equals(result.optString("state"))?"not_configured":"attention");
                    continue;
                }
                int required=0,verified=0;
                for(int i=0;i<checks.length();i++){
                    JSONObject check=checks.getJSONObject(i);
                    String state=check.optString("state");
                    if("optional".equals(state))continue;
                    required++;
                    if("verified".equals(state))verified++;
                    else if(!row.has("issue")&&check.optString("id").matches("[a-z_]{1,48}"))row.put("issue",check.optString("id"));
                }
                row.put("required",required).put("verified",verified)
                    .put("state",required>0&&required==verified&&result.optBoolean("ready")?"verified":"attention");
            }
            if(!context.getSharedPreferences("session-restoration",Context.MODE_PRIVATE).edit().putString("last_restore",receipt.toString()).commit())
                android.util.Log.w("TRASC","Unable to save restore results on this device");
        }catch(Exception error){
            // The restore itself is already committed. A history failure must not report it as failed.
            android.util.Log.w("TRASC","Could not record the restore summary",error);
        }
        return receipt;
    }
    private org.json.JSONArray worldCatalog() throws Exception {
        org.json.JSONArray catalog = new org.json.JSONArray();
        for (String id : profiles.ids()) catalog.put(WorldTemplate.worldRecord(profiles,id));
        return catalog;
    }
    private JSONObject setupSnapshots() throws Exception {
        JSONObject result=new JSONObject();
        for(String id:profiles.ids()) {
            File folder=new File(profiles.home(id),"work"),settingsFile=new File(folder,"settings.json"),ledger=new File(folder,"setup-progress.json");
            JSONObject value=new JSONObject().put("profile",id).put("configured",settingsFile.isFile());
            try {
                if(settingsFile.isFile()&&settingsFile.length()<=131072) {
                    JSONObject settings=new JSONObject(new String(Files.readAllBytes(settingsFile.toPath()),StandardCharsets.UTF_8));
                    String epoch=settings.optString("setup_restore_epoch",settings.optString("bot_database_epoch","installed"));
                    value.put("origin",settings.has("setup_restored_at")?"restored":"installed");
                    if(ledger.isFile()&&ledger.length()<=8*1024*1024) {
                        JSONObject saved=new JSONObject(new String(Files.readAllBytes(ledger.toPath()),StandardCharsets.UTF_8));
                        if(profiles.family(id).equals(saved.optString("profile"))&&epoch.equals(saved.optString("epoch"))) {
                            translateReceipt(saved, id, profiles.family(id));
                            value.put("saved",saved);
                        }
                    }
                }
            }catch(Exception error){value.put("error","Saved check unavailable; open this profile and check again.");}
            result.put(id,value);
        }
        return result;
    }
    /** Restore invalidates old evidence; inspect each included profile without starting a game. */
    private JSONObject verifyRestoredProfiles(SessionArchive.RestorePlan plan,JSONObject results,String recovery) throws Exception {
        String selected=profiles.current();JSONObject receipt=null;sessionPhase="checking";
        try {
            for(String id:plan.worlds) {
                if("keep".equals(plan.effects.get(id+"/work")))continue;
                try {
                    bindProfile(id);
                    if(!installed()||!new File(work,"settings.json").isFile()) {
                        results.put(id,new JSONObject().put("state","not_configured"));continue;
                    }
                    status="Checking restored "+plan.name(id)+"…";
                    start();awaitJob("setup_scan",new JSONObject().put("allow_database_start",true).put("__profile",id));
                    results.put(id,request("setup_status",new JSONObject()).getJSONObject("result"));
                }catch(Exception error){
                    results.put(id,new JSONObject().put("state","attention").put("error",error.getMessage()));
                }finally{
                    // A large multi-world restore may be interrupted during shutdown
                    // or the next scan. Keep completed checks and mark the rest unchecked.
                    receipt=saveRestoreResult(plan,results,recovery);
                    if(alive())stop();
                }
            }
        }finally{
            // A timed-out shutdown may still own the process. Do not discard
            // that handle by rebinding while it is alive.
            if(!alive())bindProfile(selected);
        }
        return receipt!=null?receipt:saveRestoreResult(plan,results,recovery);
    }
    JSONObject browseFiles(JSONObject args)throws Exception {
        if(recoveryError!=null)throw new IOException(recoveryError);
        Object offset=args.opt("offset"),limit=args.opt("limit"),query=args.opt("query"),path=args.opt("path");
        if(offset!=null&&!(offset instanceof Integer)||limit!=null&&!(limit instanceof Integer)
                ||query!=null&&!(query instanceof String)||path!=null&&!(path instanceof String))throw new IOException("Invalid file browser request");
        StorageFiles.Page page=StorageFiles.browse(work,args.optString("path",""),args.optString("query",""),args.optInt("offset",0),args.optInt("limit",200));
        org.json.JSONArray items=new org.json.JSONArray();
        for(StorageFiles.Entry e:page.items)items.put(new JSONObject().put("name",e.name).put("path",e.path)
            .put("directory",e.directory).put("size",e.size).put("deletable",e.deletable).put("protection",e.protection));
        return new JSONObject().put("path",page.path).put("items",items).put("total",page.total)
            .put("offset",page.offset).put("limit",page.limit).put("next_offset",page.nextOffset==null?JSONObject.NULL:page.nextOffset);
    }
    // Off the UI thread. Android data bytes already include the cache.
    private long installedBytes() {
        try {
            android.app.usage.StorageStatsManager manager=context.getSystemService(android.app.usage.StorageStatsManager.class);
            android.os.storage.StorageManager disks=context.getSystemService(android.os.storage.StorageManager.class);
            android.app.usage.StorageStats stats=manager.queryStatsForUid(
                disks.getUuidForPath(context.getFilesDir()),android.os.Process.myUid());
            return Math.addExact(stats.getAppBytes(),stats.getDataBytes());
        } catch(IOException|RuntimeException unavailable) {return -1;}
    }

    private String storagePrefs(String id){return "custom".equals(id)?"world-storage":"world-storage-"+id;}

    private void clearPreferences(String id)throws IOException {
        for(String group:new String[]{"client-controls","companion-crops"}){
            android.content.SharedPreferences prefs=context.getSharedPreferences(group,Context.MODE_PRIVATE);
            android.content.SharedPreferences.Editor edit=prefs.edit();
            for(String key:prefs.getAll().keySet())if(key.startsWith(id+"."))edit.remove(key);
            if(!edit.commit())throw new IOException("Could not reset this world's controls");
        }
        // A retained "checks passed" row could otherwise appear to describe
        // an empty profile. Keep all other rows and global launcher settings.
        android.content.SharedPreferences receipts=context.getSharedPreferences("session-restoration",Context.MODE_PRIVATE);
        JSONObject last=lastRestore(receipts),rows=last.optJSONObject("profiles");
        if(rows!=null&&rows.has(id)){
            rows.remove(id);
            if(id.equals(last.optString("selected")))last.remove("selected");
            android.content.SharedPreferences.Editor edit=receipts.edit();
            if(rows.length()==0)edit.remove("last_restore");
            else edit.putString("last_restore",last.toString());
            if(!edit.commit())throw new IOException("Could not reset the selected restore result");
        }
        if(!context.getSharedPreferences("client-compatibility-warnings",Context.MODE_PRIVATE)
                .edit().remove(id+".enabled").commit()||!context.getSharedPreferences(storagePrefs(id),Context.MODE_PRIVATE)
                .edit().clear().commit())throw new IOException("Could not reset the selected world's preferences");
    }

    JSONObject profileData(String operation,JSONObject args)throws Exception {
        requireRecovered();
        ClientRuntime client=ClientRuntime.get(context);
        synchronized(client){synchronized(this) {
            String id=boundProfile;
            if(!id.equals(args.optString("__profile"))||!id.equals(profiles.current()))
                throw new IOException("Active profile changed. Review this world again.");
            if(alive()||installing||archiveBusy||sessionBusy||client.alive()||client.busy)
                throw new IOException("Stop the client and server runtime and finish transfers before clearing a world");
            client.releaseIdleResources();
            ProfileClear target=new ProfileClear(profiles,context.getCacheDir(),id);
            JSONObject result=new JSONObject().put("profile",id).put("name",profiles.displayName(id));
            if("profile_clear_review".equals(operation)){
                clearReview=target.review();
                return result.put("token",clearReview.token).put("bytes",clearReview.bytes).put("files",clearReview.files);
            }
            ProfileClear.Review prior=clearReview;
            clearReview=null;
            if(!"profile_clear".equals(operation)||!Boolean.TRUE.equals(args.opt("confirmed")))
                throw new IOException("Confirm removal of this profile's data");
            try{
                target.clear(prior,args.getString("token"),args.getString("typed"),this::clearPreferences,index->{});
                bindProfile(id);
                client.bindProfile(id);
                return result.put("cleared",true).put("free_bytes",home.getUsableSpace());
            }catch(Exception failure){
                if(new File(profiles.base,".clear-"+id).exists())
                    recoveryError="Profile clear interrupted. Reopen the app to finish recovery.";
                throw failure;
            }
        }}
    }

    JSONObject worldStorage(String operation,JSONObject args)throws Exception {
        requireRecovered();
        if(WorldProfiles.isAdditional(boundProfile)||!boundProfile.equals(profiles.current())||!boundProfile.equals(args.optString("__profile")))
            throw new IOException("Choose the active built-in world and scan again");
        JSONObject result=new JSONObject().put("profile",boundProfile);
        if(operation.equals("world_storage_retention")) {
            if(!(args.opt("enabled") instanceof Boolean))throw new IOException("Choose a retention setting");
            WorldStorage.retention(work,boundProfile,args.getBoolean("enabled"));
            return result.put("enabled",args.getBoolean("enabled"));
        }
        if(operation.equals("world_storage_delete")) {
            if(!Boolean.TRUE.equals(args.opt("confirmed")))throw new IOException("Confirm permanent deletion");
            org.json.JSONArray request=args.getJSONArray("paths");
            if(request.length()<1||request.length()>500)throw new IOException("Select up to 500 copies");
            List<String> selected=new ArrayList<>();
            for(int i=0;i<request.length();i++){
                if(!(request.get(i) instanceof String))throw new IOException("Invalid backup selection");
                selected.add(request.getString(i));
            }
            long removed=WorldStorage.delete(work,boundProfile,selected,args.getString("token"),args.optString("discard",""));
            context.getSharedPreferences(storagePrefs(boundProfile),Context.MODE_PRIVATE).edit()
                .putLong("removed_bytes",removed).putLong("deleted_ms",System.currentTimeMillis()).apply();
            return result.put("removed",removed).put("free_bytes",home.getUsableSpace());
        }
        WorldStorage.Review review=WorldStorage.scan(work,boundProfile);
        org.json.JSONArray rows=new org.json.JSONArray();
        for(WorldStorage.Item item:review.items)rows.put(new JSONObject().put("path",item.path).put("kind",item.kind)
                .put("created",item.created).put("bytes",item.bytes).put("files",item.files).put("suggested",item.suggested));
        JSONObject totals=new JSONObject();
        for(WorldStorage.Item item:review.items)totals.put(item.kind,totals.optLong(item.kind)+item.bytes);
        totals.put("scanned_ms",System.currentTimeMillis()).put("app_bytes",installedBytes()).put("retain_latest",review.retain);
        context.getSharedPreferences(storagePrefs(boundProfile),Context.MODE_PRIVATE).edit().putString("scan",totals.toString()).apply();
        return result.put("items",rows).put("token",review.token).put("retain",review.retain)
                .put("can_discard",review.canDiscard).put("protected_folders",review.protectedFolders)
                .put("app_bytes",totals.getLong("app_bytes")).put("free_bytes",home.getUsableSpace());
    }
    /** MainActivity owns client/runtime monitors and the exclusive profile reservation. */
    JSONObject cleanupFiles(String operation,JSONObject args)throws Exception {
        if(recoveryError!=null)throw new IOException(recoveryError);
        if(new File(home,"session-swap.properties").exists())throw new IOException("Session recovery must finish before deleting files");
        org.json.JSONArray requested=args.getJSONArray("paths");
        if(requested.length()==0||requested.length()>500)throw new IOException("Select between 1 and 500 files or folders");
        List<String> paths=new ArrayList<>();
        for(int i=0;i<requested.length();i++){Object p=requested.get(i);if(!(p instanceof String))throw new IOException("Invalid file selection");paths.add((String)p);}
        if(operation.equals("file_delete_preview")) {
            StorageFiles.Preview preview=StorageFiles.preview(work,paths);
            return new JSONObject().put("token",preview.token).put("paths",new org.json.JSONArray(preview.paths))
                .put("bytes",preview.bytes).put("files",preview.files);
        }
        StorageFiles.Result removed=StorageFiles.delete(work,paths,args.getString("token"));
        return new JSONObject().put("bytes",removed.bytes).put("files",removed.files).put("paths",new org.json.JSONArray(removed.paths))
            .put("free_bytes",home.getUsableSpace()).put("message","Deleted "+removed.paths.size()+" selected files or folders.");
    }
    synchronized JSONObject logRetention(JSONObject args)throws Exception {
        if(sessionBusy)throw new IOException("Wait for the profile backup or restore");
        if(args.has("count")) {
            Object value=args.get("count");
            if(!(value instanceof Integer)||((Integer)value)<2||((Integer)value)>5)
                throw new IOException("Choose 2, 3, 4 or 5 older logs");
            LogRetention.save(work,(Integer)value);
        }
        long[] removed=args.has("count")?LogRetention.prune(work):new long[]{0,0};
        return new JSONObject().put("count",LogRetention.count(work)).put("removed_files",removed[0])
            .put("removed_bytes",removed[1]).put("message","Log retention saved. Removed "+removed[0]+" older logs; current logs are kept.");
    }
    synchronized JSONObject logs(String name)throws Exception {
        org.json.JSONArray entries=new org.json.JSONArray(),names=new org.json.JSONArray();
        for(LogCatalog.Entry entry:logCatalog.scan(work,System.currentTimeMillis())) {
            names.put(entry.name);
            entries.put(new JSONObject().put("name",entry.name).put("category",entry.category)
                .put("size",entry.size).put("modified_ms",entry.modified).put("active",entry.active));
        }
        return new JSONObject().put("text",name.isEmpty()?"":LocalLogs.tail(work,name))
            .put("names",names).put("entries",entries).put("profile",boundProfile)
            .put("active_window_ms",LogCatalog.ACTIVE_WINDOW_MS);
    }
    synchronized JSONObject clearLogs(JSONObject args,boolean clientActive)throws Exception {
        long[] cleared=LogCleanup.clear(work,args.optString("mode"),System.currentTimeMillis(),
            alive()||installing||sessionBusy||clientActive);
        return new JSONObject().put("cleared_files",cleared[0]).put("cleared_bytes",cleared[1])
            .put("message","Reset "+cleared[0]+" diagnostic log files to 0 bytes.");
    }
    private void captureFerryDiagnostics() {
        if(!alive()||!"custom".equals(profiles.family(boundProfile)))return;
        try {
            JSONObject snapshot=request("ferry_diagnostics",new JSONObject(),5000);
            if(!snapshot.optBoolean("ok"))throw new IOException(snapshot.optString("error"));
        }catch(Exception e){recordFailure("ferry_diagnostics",e);}
    }
    synchronized JSONObject exportLogs()throws Exception {
        if(sessionBusy)throw new IOException("Wait for the profile backup or restore before exporting logs");
        try{AndroidExitDiagnostics.collect(context,work);}catch(Exception e){recordFailure("android_exit_diagnostics",e);}
        // Export still works offline. When available, refresh only the bounded
        // ferry diagnostic snapshot; no settings, credentials or API token.
        captureFerryDiagnostics();
        JSONObject metadata=new JSONObject().put("version",BuildConfig.VERSION_NAME)
            .put("created_utc",java.time.Instant.now().toString()).put("native",nativeState())
            .put("client",ClientRuntime.get(context).state())
            .put("android_sdk",android.os.Build.VERSION.SDK_INT).put("device",android.os.Build.MODEL);
        metadata.put("log_retention",LogRetention.count(work));
        if(!WorldProfiles.isAdditional(boundProfile)) {
            android.content.SharedPreferences storage=context.getSharedPreferences(storagePrefs(boundProfile),Context.MODE_PRIVATE);
            metadata.put("app_bytes",installedBytes());
            if(storage.contains("scan"))metadata.put("last_storage_scan",new JSONObject(storage.getString("scan","{}")));
            if(storage.contains("deleted_ms"))metadata.put("last_storage_cleanup",new JSONObject()
                    .put("deleted_ms",storage.getLong("deleted_ms",0)).put("removed_bytes",storage.getLong("removed_bytes",0)));
        }
        File archive=LocalLogs.export(work,metadata.toString(2));
        return new JSONObject().put("file","exports/"+archive.getName());
    }
    void recordFailure(String operation,Exception error) {recordFailure(work,operation,error);}
    static void recordFailure(File work,String operation,Exception error) {
        try{LocalLogs.failure(work,operation,error);}catch(IOException ignored){android.util.Log.e("TRASC",operation+" failed",error);}
    }
    private ServerRuntimeArchive runtimeArchive() throws Exception {
        String family=ServerRuntimeArchive.imageFamily(profiles.activeFamily());
        synchronized(runtimeArchives) {
            ServerRuntimeArchive archive=runtimeArchives.get(family);
            if(archive==null) {
                try(InputStream in=context.getAssets().open("server-runtime-lock.json")) {
                    JSONObject lock=new JSONObject(readText(in,16384));
                    if(lock.getInt("format")!=1)throw new IOException("Unsupported packaged runtime lock");
                    JSONObject entry=lock.getJSONObject("archives").getJSONObject(family);
                    archive=new ServerRuntimeArchive(new File(context.getNoBackupFilesDir(),"server-runtime-archives"),
                            family,entry.getString("version"),entry.getString("sha256"),entry.getLong("bytes"),
                            entry.getString("url"),entry.getString("file"));
                    runtimeArchives.put(family,archive);
                }
            }
            return archive;
        }
    }
    private JSONObject runtimeArchiveState(JSONObject installedMarker) throws Exception {
        ServerRuntimeArchive archive=runtimeArchive();
        String installedSha=installedMarker.optString("archive_sha256");
        return new JSONObject().put("version",archive.version).put("sha256",archive.sha256).put("bytes",archive.bytes)
                .put("filename",archive.filename).put("available",archive.available()).put("busy",archiveBusy)
                .put("installed_sha256",installedSha).put("matches_installed",archive.sha256.equals(installedSha));
    }
    String runtimeArchiveFilename() throws Exception { return runtimeArchive().filename; }

    private File obtainArchive(ServerRuntimeArchive archive) throws Exception {
        if(archive.available()){
            status="Verifying saved runtime archive…";
            return archive.verifyRetained(copied->{});
        }
        status="Downloading "+archive.filename+"…";
        HttpURLConnection connection=openDownload(archive.url);
        try {
            long length=connection.getContentLengthLong();
            if(length>=0 && length!=archive.bytes)throw new IOException("Download size differs from the packaged runtime lock");
            try(InputStream in=connection.getInputStream()){
                return archive.retain(in,count->status="Downloading runtime archive · "+(count/1048576)+" MiB");
            }
        } finally {connection.disconnect();}
    }
    private synchronized void beginArchiveTransfer() throws IOException {
        requireRecovered();
        if(archiveBusy||installing||sessionBusy)throw new IOException("Finish the current runtime or session transfer first");
        archiveBusy=true;
    }
    void downloadRuntimeArchive() throws Exception {
        beginArchiveTransfer();
        try { obtainArchive(runtimeArchive()); status="Runtime archive verified and ready to save."; }
        finally { archiveBusy=false; }
    }
    void saveRuntimeArchive(android.net.Uri destination) throws Exception {
        beginArchiveTransfer();
        try {
            ServerRuntimeArchive archive=runtimeArchive();
            status="Verifying runtime archive before export…";
            File source=archive.verifyRetained(copied->{});
            try(InputStream in=new FileInputStream(source);
                    OutputStream out=context.getContentResolver().openOutputStream(destination,"wt")){
                if(out==null)throw new IOException("Cannot write the selected runtime archive destination");
                SessionTransfer.copy(in,out,archive.bytes,null,message->status=message);
            }
            status="Runtime archive saved.";
        } finally { archiveBusy=false; }
    }
    void installOnline() throws Exception {
        beginInstall();
        try {
            ServerRuntimeArchive archive=runtimeArchive();
            installArchive(obtainArchive(archive),archive);
        } finally {installing=false;}
    }
    void installOffline(InputStream in) throws Exception {
        beginInstall();
        try {
            ServerRuntimeArchive archive=runtimeArchive();
            status="Verifying selected runtime archive…";
            File retained=archive.retain(in,count->status="Importing runtime archive · "+(count/1048576)+" MiB");
            installArchive(retained,archive);
        } finally {installing=false;}
    }
    void beginInstall() throws IOException {
        synchronized(this) {
            requireRecovered();
            if(alive() || installing || archiveBusy || sessionBusy) throw new IOException("Stop the runtime and finish any session transfer before installing it");
            if(!Arrays.asList(android.os.Build.SUPPORTED_ABIS).contains("arm64-v8a")) throw new IOException("An ARM64 Android device is required");
            installing=true;
        }
    }
    private void awaitJob(String operation) throws Exception {
        awaitJob(operation,new JSONObject());
    }
    private void awaitJob(String operation,JSONObject args) throws Exception {
        JSONObject response=request(operation,args);
        if(!response.getBoolean("ok"))throw new IOException(response.optString("error"));
        String id=response.getJSONObject("result").getString("id");
        for(;;) {
            if(!alive())throw new IOException("Runtime stopped before the operation completed");
            JSONObject state=request("state",new JSONObject());
            if(!state.getBoolean("ok"))throw new IOException(state.optString("error"));
            org.json.JSONArray jobs=state.getJSONObject("result").getJSONArray("jobs");
            for(int i=0;i<jobs.length();i++) {
                JSONObject job=jobs.getJSONObject(i);
                if(!id.equals(job.getString("id")))continue;
                if("done".equals(job.getString("status")))return;
                if(Arrays.asList("error","cancelled").contains(job.getString("status")))throw new IOException(job.optString("error"));
            }
            Thread.sleep(500);
        }
    }
    synchronized JSONObject cancelSession()throws Exception {
        if(!sessionBusy||!sessionCancellable)throw new IOException("No cancellable session transfer is active");
        sessionCancelled=true;status="Cancelling session transfer…";return new JSONObject().put("cancelled",true).put("message",status);
    }
    SessionArchive.Progress sessionProgress(String phase) {
        sessionPhase=phase;return new SessionArchive.Progress(){
            public void update(String text){status=text;}
            public void bytes(long done,long total){sessionBytes=done;sessionTotal=total;}
            public void check()throws IOException {if(sessionCancelled||Thread.currentThread().isInterrupted())throw new InterruptedIOException("Session transfer cancelled; existing worlds are unchanged");}
        };
    }
    void beginSessionTransport(String phase)throws IOException {beginSession();sessionPhase=phase;}
    void endSessionTransport(){sessionCancellable=false;sessionPhase="idle";sessionBusy=false;profiles.endMaintenance();}
    private void beginSession()throws IOException {
        // Reserve first, but never hold the runtime monitor while existing requests drain:
        // a status/log request may need that monitor before it can release its profile lease.
        synchronized(this) {
            if(recoveryError!=null)throw new IOException(recoveryError);
            if(sessionBusy||installing||archiveBusy||ClientRuntime.get(context).busy)throw new IOException("Wait for the current runtime, client or session operation");
            sessionBusy=true;sessionCancelled=false;sessionCancellable=false;sessionBytes=0;sessionTotal=-1;sessionPhase="preparing";
        }
        try {profiles.beginSessionMaintenance();sessionCancellable=true;}
        catch(IOException e){sessionCancellable=false;sessionPhase="idle";sessionBusy=false;throw e;}
    }
    /** Local copy in work/exports, kept for the native bridge; the launcher saves straight to a chosen document instead. */
    JSONObject backupSession()throws Exception {
        beginSession();
        try {return backupSessionReserved(null);}
        finally {endSessionTransport();}
    }
    /** Document export: MainActivity reserved the transfer with beginSessionTransport and ends it, like All Profile Backup. */
    JSONObject backupSession(OutputStream output)throws Exception {
        if(output==null||!sessionBusy)throw new IOException("Choose where to save the Single Profile Backup first");
        return backupSessionReserved(output);
    }
    private JSONObject backupSessionReserved(OutputStream output)throws Exception {
        // A streamed export writes no private ZIP; the cache path only anchors the small space check.
        File target=output==null?new File(work,"exports/session-"+System.currentTimeMillis()+".zip"):new File(context.getCacheDir(),"single-world-stream.zip");
        try {
            ClientRuntime.get(context).stop();
            start();
            status="Stopping the server and making a database snapshot…";
            awaitJob("prepare_session_backup");
            stop();
            if(alive())throw new IOException("Runtime must be stopped before copying session files");
            target.getParentFile().mkdirs();
            SessionArchive.create(rootfs,work,target,BuildConfig.VERSION_NAME,profiles.current(),profiles.definitions(),sessionProgress("archive"),output);
            status="Single Profile Backup ready. Runtime stopped; open runtime to continue.";
            if(output!=null)return new JSONObject().put("message","Single Profile Backup saved to the selected destination. The runtime is stopped.");
            return new JSONObject().put("file","exports/"+target.getName()).put("message","Single Profile Backup created. Save it outside the app. The runtime is stopped.");
        } catch(Exception e) {
            if(output==null)target.delete();
            boolean running=alive();
            recordFailure("session_backup",e);
            if(e instanceof InterruptedIOException) {
                // Keep the type so MainActivity reports Cancel as cancelled and deletes the partial document.
                status="Single Profile Backup cancelled; no backup was saved."+(running?" See Logs for details.":" Runtime is stopped; open runtime to continue.");
                InterruptedIOException cancelled=new InterruptedIOException(status);cancelled.initCause(e);throw cancelled;
            }
            status="Session backup failed: "+e.getMessage()+(running?". See Logs for details.":". Runtime is stopped. Logs are still available; open runtime to continue.");
            throw new IOException(status,e);
        }
    }
    /** This backend does not keep inactive world processes alive. Start only complete installed runtimes to checkpoint MariaDB. */
    private void quiesceAllProfiles()throws Exception {
        ClientRuntime.get(context).stop();String selected=profiles.current();boolean selectedPrepared=false;
        try {
            if(alive()) {assertNoJobs();awaitJob("prepare_session_backup");stop();selectedPrepared=true;}
            for(String id:profiles.ids()) {
                sessionProgress("checkpoint").check();if(id.equals(selected)&&selectedPrepared)continue;
                File candidate=profiles.home(id),candidateRoot=new File(candidate,"rootfs"),candidateWork=new File(candidate,"work");
                if(!new File(candidateRoot,"etc/trasc-runtime.json").isFile()||!new File(candidateWork,"settings.json").isFile()) {
                    File database=new File(candidateWork,"database");File[] data=database.listFiles();
                    if(data!=null&&data.length>0)throw new IOException("Cannot verify the stopped database in incomplete world: "+id);
                    continue; // Partial/offline imports need no unavailable runtime launch.
                }
                bindProfile(id);status="Preparing "+profiles.displayName(id)+" for backup…";start();assertNoJobs();awaitJob("prepare_session_backup");stop();
                if(alive())throw new IOException("A world runtime did not stop cleanly: "+id);
            }
        } finally {
            try {if(alive())stop();}finally {
                if(!alive())bindProfile(selected);
                else {recoveryError="A world runtime failed to stop during backup. Reopen the app after checking shutdown logs.";status=recoveryError;}
            }
        }
    }
    private void assertNoJobs()throws Exception {
        if(!alive())return;
        org.json.JSONArray jobs=request("state",new JSONObject()).getJSONObject("result").getJSONArray("jobs");
        for(int i=0;i<jobs.length();i++)if(Arrays.asList("queued","running").contains(jobs.getJSONObject(i).getString("status")))throw new IOException("Finish the active operation before transferring all worlds");
    }
    private File preferencesSnapshot(JSONObject launcher)throws Exception {
        Properties props=new Properties();org.json.JSONArray controls=new org.json.JSONArray();
        for(Map.Entry<String,?> e:context.getSharedPreferences("client-controls",Context.MODE_PRIVATE).getAll().entrySet()) {
            controls.put(controlPreference(e.getKey(),e.getValue()));
        }
        props.setProperty("client_controls",controls.toString());
        String theme=launcher==null?"default":launcher.optString("theme","default");
        if(!Arrays.asList("default","necromancer","monk","1999").contains(theme))throw new IOException("Unknown launcher appearance");
        props.setProperty("launcher_preferences",new JSONObject().put("theme",theme).toString());
        File file=File.createTempFile("session-preferences-",".properties",context.getCacheDir());
        try(FileOutputStream out=new FileOutputStream(file)){props.store(out,"Saved client controls and launcher appearance");out.getFD().sync();}
        try{checkedPreferences(file);return file;}catch(Exception e){file.delete();throw e;}
    }
    private JSONObject controlPreference(String key,Object value)throws Exception {
        String type=value instanceof Boolean?"boolean":value instanceof Float?"float":value instanceof Integer?"int":value instanceof Long?"long":value instanceof String?"string":"unsupported";
        if(type.equals("unsupported"))throw new IOException("Unsupported saved client control preference");return new JSONObject().put("key",key).put("type",type).put("value",value);
    }
    private void preserveOmittedControls(Properties preferences,Properties manifest)throws Exception {
        Map<String,JSONObject> archived=new LinkedHashMap<>(),current=new LinkedHashMap<>();org.json.JSONArray values=new org.json.JSONArray(preferences.getProperty("client_controls"));
        for(int i=0;i<values.length();i++){JSONObject item=values.getJSONObject(i);archived.put(item.getString("key"),item);}
        for(Map.Entry<String,?> e:context.getSharedPreferences("client-controls",Context.MODE_PRIVATE).getAll().entrySet())current.put(e.getKey(),controlPreference(e.getKey(),e.getValue()));
        org.json.JSONArray merged=new org.json.JSONArray();for(JSONObject item:SessionPreferences.forRestore(archived,current,profiles.ids(),manifest).values())merged.put(item);preferences.setProperty("client_controls",merged.toString());
    }
    private Properties checkedPreferences(File file)throws Exception {
        if(!Files.isRegularFile(file.toPath(),java.nio.file.LinkOption.NOFOLLOW_LINKS)||file.length()>131072)throw new IOException("Invalid All Profile Backup device settings");
        Properties p=new Properties();try(InputStream in=new FileInputStream(file)){p.load(in);}
        org.json.JSONArray values=new org.json.JSONArray(p.getProperty("client_controls","[]"));if(values.length()>1000)throw new IOException("Too many control preferences");
        Set<String> keys=new HashSet<>();
        for(int i=0;i<values.length();i++) {
            JSONObject item=values.getJSONObject(i);String key=item.getString("key"),type=item.getString("type");
            if(key.length()>200||!keys.add(key)||!Arrays.asList("boolean","float","int","long","string").contains(type))throw new IOException("Invalid control preference");
            if(type.equals("boolean"))item.getBoolean("value");else if(type.equals("float")){if(!Double.isFinite(item.getDouble("value"))||!Float.isFinite((float)item.getDouble("value")))throw new IOException("Invalid control coordinate");}
            else if(type.equals("int"))item.getInt("value");else if(type.equals("long"))item.getLong("value");else if(item.getString("value").length()>8192)throw new IOException("Invalid control preference value");
        }
        JSONObject launcher=new JSONObject(p.getProperty("launcher_preferences","{}"));
        if(!Arrays.asList("default","necromancer","monk","1999").contains(launcher.getString("theme")))throw new IOException("Invalid launcher appearance");return p;
    }
    private JSONObject applyAllPreferences()throws IOException {
        File file=new File(context.getFilesDir(),"session-preferences.properties");if(!file.isFile())return null;
        try {
            Properties p=checkedPreferences(file);String activation=p.getProperty("activation","");
            android.content.SharedPreferences receipts=context.getSharedPreferences("session-restoration",Context.MODE_PRIVATE);
            if(!activation.equals(receipts.getString("activation",null))) {
                android.content.SharedPreferences.Editor edit=context.getSharedPreferences("client-controls",Context.MODE_PRIVATE).edit().clear();
                org.json.JSONArray values=new org.json.JSONArray(p.getProperty("client_controls"));
                for(int i=0;i<values.length();i++){JSONObject v=values.getJSONObject(i);String key=v.getString("key");switch(v.getString("type")) {
                    case "boolean":edit.putBoolean(key,v.getBoolean("value"));break;case "float":edit.putFloat(key,(float)v.getDouble("value"));break;
                    case "int":edit.putInt(key,v.getInt("value"));break;case "long":edit.putLong(key,v.getLong("value"));break;case "string":edit.putString(key,v.getString("value"));break;
                }}
                if(!edit.commit()||!receipts.edit().putString("activation",activation).putString("launcher_preferences",p.getProperty("launcher_preferences")).commit())throw new IOException("Could not apply restored device settings");
            }
            return new JSONObject(p.getProperty("launcher_preferences"));
        } catch(Exception e){throw new IOException("Cannot recover restored device settings",e);}
    }
    JSONObject backupAllSessions(JSONObject launcher,OutputStream output)throws Exception {
        boolean own=!sessionBusy;if(own)beginSession();String selected=profiles.current();File prefs=null;
        File target=output==null?new File(work,"exports/all-worlds-"+System.currentTimeMillis()+".zip"):new File(context.getCacheDir(),"all-world-stream.zip");
        try {
            quiesceAllProfiles();prefs=preferencesSnapshot(launcher);SessionArchive.Progress progress=sessionProgress("archive");
            SessionArchive.createAll(context.getFilesDir(),target,BuildConfig.VERSION_NAME,selected,prefs,progress,output);
            status="All registered worlds backed up. Client and server runtimes are stopped.";
            JSONObject result=new JSONObject().put("message",status).put("profiles",new org.json.JSONArray(profiles.ids()));
            if(output==null)result.put("file","exports/"+target.getName());return result;
        } catch(Exception e){if(output==null)target.delete();recordFailure("session_backup_all",e);throw e;}
        finally {if(prefs!=null)prefs.delete();if(own)endSessionTransport();}
    }
    private boolean stagedConfiguration(File world,String relative)throws IOException {
        java.nio.file.Path root=world.toPath(),target=SessionArchive.confined(root,relative),current=root;
        for(java.nio.file.Path part:root.relativize(target)) {
            current=current.resolve(part);if(Files.isSymbolicLink(current))throw new IOException("Restored configuration cannot contain symbolic links: "+relative);
            if(!current.equals(target)&&Files.exists(current,java.nio.file.LinkOption.NOFOLLOW_LINKS)&&!Files.isDirectory(current,java.nio.file.LinkOption.NOFOLLOW_LINKS))throw new IOException("Invalid configuration directory: "+relative);
        }
        if(!Files.exists(target,java.nio.file.LinkOption.NOFOLLOW_LINKS))return false;
        if(!Files.isRegularFile(target,java.nio.file.LinkOption.NOFOLLOW_LINKS))throw new IOException("Configuration must be a regular file: "+relative);return true;
    }
    void validateStagedWorld(File world,String family,String profile)throws Exception {
        File settingsFile=new File(world,"work/settings.json");
        if(stagedConfiguration(world,"rootfs/etc/trasc-runtime.json")) {
            JSONObject marker=runtimeMarker(new File(world,"rootfs"));
            ServerRuntimeIdentity.validateSession(family,marker.optInt("format"),marker.optString("architecture"),marker.optString("profile"),marker.optString("runtime"),marker.optInt("build_adapter"));
        }
        if(stagedConfiguration(world,"work/settings.json")) {
            if(!Files.isRegularFile(settingsFile.toPath(),java.nio.file.LinkOption.NOFOLLOW_LINKS)||settingsFile.length()>131072)throw new IOException("Invalid "+family+" settings");
            JSONObject settings=new JSONObject(new String(Files.readAllBytes(settingsFile.toPath()),StandardCharsets.UTF_8));
            if(!family.equals(settings.optString("profile","custom"))||!settings.getString("database").matches("[A-Za-z0-9_]+"))throw new IOException("World settings do not match "+family);
            for(String key:new String[]{"db_password","root_password"})if(!settings.getString(key).matches("[0-9a-f]{40}"))throw new IOException("Invalid database credentials in "+family);
            String previous=settings.optString("bot_database_epoch","");
            settings.remove("world_restore_binding");
            settings.put("bot_database_epoch",java.util.UUID.randomUUID().toString().replace("-",""));
            settings.put("setup_restore_epoch",java.util.UUID.randomUUID().toString()).put("setup_restored_at",System.currentTimeMillis()/1000.0);
            // Only the staged, verified full profile can request a local recheck.
            // Never carry a previous request through an imported settings file.
            String active="work/backups/world-update/active.json";
            if("custom".equals(profile)&&"custom".equals(family)&&previous.matches("[a-f0-9]{32}")
                    &&settings.optBoolean("database_imported")&&stagedConfiguration(world,active)
                    &&!stagedConfiguration(world,"work/backups/world-update/pending.json")
                    &&Files.isDirectory(world.toPath().resolve("work/database"),java.nio.file.LinkOption.NOFOLLOW_LINKS)
                    &&Files.isDirectory(world.toPath().resolve("work/database/mysql"),java.nio.file.LinkOption.NOFOLLOW_LINKS)) {
                settings.put("world_restore_binding",new JSONObject().put("previous",previous)
                    .put("current",settings.getString("bot_database_epoch"))
                    .put("restore",settings.getString("setup_restore_epoch"))
                    .put("sha256",sha256(new File(world,active))));
            }
            int settingsMode=SessionArchive.mode(settingsFile.toPath());File temp=new File(settingsFile.getParentFile(),"settings.session-new");
            try{try(FileOutputStream out=new FileOutputStream(temp)){out.write(settings.toString(2).getBytes(StandardCharsets.UTF_8));out.getFD().sync();}
                SessionArchive.chmod(temp.toPath(),settingsMode);Files.move(temp.toPath(),settingsFile.toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE,java.nio.file.StandardCopyOption.REPLACE_EXISTING);AllProfileSwap.syncDirectory(settingsFile.getParentFile());
            }finally{Files.deleteIfExists(temp.toPath());}
        }
    }
    JSONObject restoreAllSessions(File archive,SessionArchive.RestorePlan approved)throws Exception {
        boolean own=!sessionBusy;if(own)beginSession();File staging=new File(context.getFilesDir(),"all-session-stage");
        String previous=profiles.current();boolean activated=false;
        try {
            Properties header=SessionArchive.readManifest(archive);if(!SessionArchive.allProfiles(header))throw new IOException("Choose an All Profile Backup, or use Single Profile Restore for a single-profile archive");
            approved.validate(header,profiles);ClientRuntime.get(context).stop();assertNoJobs();
            if(alive()){awaitJob("prepare_session_backup");stop();}
            SessionArchive.removeTree(staging);Files.createDirectories(staging.toPath());
            Properties manifest=SessionArchive.restore(archive,staging,sessionProgress("verify"));
            for(String id:SessionArchive.archiveProfiles(manifest))validateStagedWorld(new File(staging,"worlds/"+id),approved.family(id),id);
            File preferences=new File(staging,"global/preferences.properties");Properties prefs=checkedPreferences(preferences);preserveOmittedControls(prefs,manifest);prefs.setProperty("activation",java.util.UUID.randomUUID().toString());
            try(FileOutputStream out=new FileOutputStream(preferences)){prefs.store(out,"Restored device settings");out.getFD().sync();}
            checkedPreferences(preferences);
            SessionArchive.syncDirectories(staging,sessionProgress("verify"));sessionProgress("verify").check();
            approved.validate(manifest,profiles);
            sessionCancellable=false;sessionPhase="activate";status="Activating verified worlds…";
            String recoveryCopy=AllProfileSwap.activate(context.getFilesDir(),staging,manifest.getProperty("selected_profile"),approved.replaces(),SessionArchive.includedComponents(manifest),true,approved.writesDefinitions?approved.definitions:null,i->{});activated=true;
            saveRestoreResult(approved,new JSONObject(),recoveryCopy);
            profiles.reload();bindProfile(profiles.current());ClientRuntime.get(context).bindProfile(profiles.current());JSONObject launcher=applyAllPreferences();
            JSONObject setupResults=new JSONObject();
            JSONObject receipt=verifyRestoredProfiles(approved,setupResults,recoveryCopy);
            status="All Profile Restore completed. Review each profile’s checks in Setup.";
            return new JSONObject().put("last_restore",receipt).put("message",status).put("source_version",manifest.getProperty("app_version")).put("active_profile",profiles.current()).put("launcher_preferences",launcher)
                .put("restored_activation",context.getSharedPreferences("session-restoration",Context.MODE_PRIVATE).getString("activation",null)).put("recovery_copy",recoveryCopy).put("setup_results",setupResults);
        } catch(Exception e) {
            if(activated){recoveryError="All profiles are restored; follow-up verification or device settings recovery could not finish. Force-stop and reopen the app, then use Check installed setup before starting a server.";sessionRecoveryError=recoveryError;status=recoveryError;throw new IOException(recoveryError,e);}
            if(AllProfileSwap.pending(context.getFilesDir())){sessionRecoveryError="Interrupted All Profile Restore requires force-stopping and reopening the app for recovery.";recoveryError=sessionRecoveryError;status=sessionRecoveryError;}
            throw e;
        } finally {
            if(!activated){profiles.reload();if(!alive())bindProfile(previous);}
            try{SessionArchive.removeTree(staging);}finally{if(own)endSessionTransport();}
        }
    }
    private File sessionJournal(){return new File(home,"session-swap.properties");}
    private void recoverSessionSwap()throws IOException {
        File journal=sessionJournal();if(!journal.isFile())return;
        Properties info=new Properties();try(InputStream in=new FileInputStream(journal)){info.load(in);}
        for(String name:new String[]{"rootfs","work"}) {
            File live=new File(home,name),previous=new File(home,name+"-session-previous");
            if(previous.exists()) {
                TarExtractor.remove(live);
                if(!previous.renameTo(live))throw new IOException("Could not recover previous "+name);
            } else if(!Boolean.parseBoolean(info.getProperty(name)))TarExtractor.remove(live);
        }
        if(!journal.delete())throw new IOException("Could not finish session recovery");
        status="Recovered the previous session after an interrupted restore.";
    }
    JSONObject restoreSession(File archive,SessionArchive.RestorePlan approved)throws Exception {
        // The SAF reader already owns transport through review and activation.
        boolean own=!sessionBusy;
        if(own)beginSession();
        File staging=new File(home,"session-stage");
        File world=approved.writesDefinitions?new File(staging,"worlds/"+approved.selected):staging;
        boolean activated=false;
        try {
            SessionArchive.requireProfile(archive,approved.selected);
            approved.validate(SessionArchive.readManifest(archive),profiles);
            if(approved.selected.equals(profiles.current())&&(installed()||new File(work,"settings.json").isFile())&&!approved.replaces())
                throw new IOException("Select Replace this profile before restoring");
            ClientRuntime.get(context).stop();
            if(alive()) {
                JSONObject s=request("state",new JSONObject()).getJSONObject("result");
                org.json.JSONArray jobs=s.getJSONArray("jobs");
                for(int i=0;i<jobs.length();i++)if(Arrays.asList("running","queued").contains(jobs.getJSONObject(i).getString("status")))
                    throw new IOException("Finish the active operation before restoring a session");
                status="Stopping the current session cleanly…";
                awaitJob("prepare_session_backup");
                stop();
            }
            TarExtractor.remove(staging);staging.mkdirs();
            status="Checking Single Profile Backup…";
            Properties manifest=SessionArchive.restore(archive,world,sessionProgress("verify"));
            validateStagedWorld(world,approved.family(approved.selected),approved.selected);
            approved.validate(manifest,profiles);
            sessionProgress("verify").check();sessionCancellable=false;sessionPhase="activate";
            String recoveryCopy=null;
            if(approved.writesDefinitions){
                List<String> included=Arrays.asList(approved.selected+"/rootfs",approved.selected+"/work");
                recoveryCopy=AllProfileSwap.activate(context.getFilesDir(),staging,approved.selected,approved.replaces(),included,false,approved.definitions,i->{});
                activated=true;profiles.reload();bindProfile(profiles.current());ClientRuntime.get(context).bindProfile(profiles.current());
            }else{
                Properties journal=new Properties();
                for(String name:new String[]{"rootfs","work"}) {
                    journal.setProperty(name,String.valueOf(new File(home,name).exists()));
                    TarExtractor.remove(new File(home,name+"-session-previous"));
                }
                try(FileOutputStream out=new FileOutputStream(sessionJournal())){journal.store(out,"Rollback an interrupted session activation");out.getFD().sync();}
                try {
                    for(String name:new String[]{"rootfs","work"}) {
                        File live=new File(home,name),previous=new File(home,name+"-session-previous"),next=new File(staging,name);
                        if(live.exists()&&!live.renameTo(previous))throw new IOException("Cannot preserve previous "+name);
                        if(!next.renameTo(live))throw new IOException("Cannot activate restored "+name);
                    }
                    if(!sessionJournal().delete())throw new IOException("Cannot finish session activation");
                } catch(Exception e){recoverSessionSwap();throw e;}
            }
            token=null;
            saveRestoreResult(approved,new JSONObject(),recoveryCopy);
            JSONObject setupResults=new JSONObject();
            JSONObject receipt=verifyRestoredProfiles(approved,setupResults,recoveryCopy);
            status="Single Profile Restore completed. Review this profile’s checks in Setup.";
            return new JSONObject().put("active_profile",profiles.current()).put("last_restore",receipt).put("message",status).put("source_version",manifest.getProperty("app_version")).put("setup_results",setupResults);
        } catch(Exception error) {
            if(approved.writesDefinitions&&(activated||AllProfileSwap.pending(context.getFilesDir()))) {
                sessionRecoveryError="Reopen the app to finish recovering the restored profile, then run Check installed setup.";
                recoveryError=sessionRecoveryError;status=recoveryError;
                throw new IOException(recoveryError,error);
            }
            throw error;
        } finally {try{TarExtractor.remove(staging);}finally{if(own)endSessionTransport();}}
    }
    private void installArchive(File archive,ServerRuntimeArchive pin) throws Exception {
        File staging=new File(home,"rootfs-install"), previous=new File(home,"rootfs-previous");
        TarExtractor.remove(staging); staging.mkdirs();
        try {
            status="Unpacking runtime…";
            TarExtractor.extract(archive,staging,(n)->status="Unpacking runtime · "+n+" files");
            JSONObject marker=runtimeMarker(staging);
            ServerRuntimeIdentity.validateInstall(profiles.activeFamily(),marker.optInt("format"),marker.optString("architecture"),
                marker.optString("profile"),marker.optString("runtime"),marker.optInt("build_adapter"));
            for(String needed:new String[]{"usr/bin/python3.11","usr/sbin/mariadbd","usr/bin/cmake","usr/bin/git","usr/bin/g++"})
                if(!new File(staging,needed).exists()) throw new IOException("Runtime is incomplete: "+needed);
            if(!"custom".equals(profiles.activeFamily()))
                for(String needed:new String[]{"usr/bin/ninja","usr/bin/pkg-config","usr/bin/openssl","usr/bin/luajit","usr/bin/readelf","usr/lib/aarch64-linux-gnu/ossl-modules/legacy.so"})
                    if(!new File(staging,needed).isFile())throw new IOException(profiles.displayName(profiles.current())+" runtime is incomplete: "+needed);
            if(ServerRuntimeIdentity.reusableTakpImage(profiles.activeFamily(),marker.optInt("format"),marker.optString("architecture"),
                    marker.optString("profile"),marker.optString("runtime"),marker.optInt("build_adapter"))) {
                marker.put("source_profile",marker.getString("profile")).put("source_runtime",marker.getString("runtime"))
                    .put("profile","takp").put("runtime",ServerRuntimeIdentity.TAKP_VERSION);
            }
            marker.put("archive_sha256",pin.sha256).put("archive_bytes",pin.bytes).put("archive_version",pin.version);
            write(new File(staging,"etc/trasc-runtime.json"),marker.toString(2)+"\n");
            TarExtractor.remove(previous);
            if(rootfs.exists() && !rootfs.renameTo(previous)) throw new IOException("Could not preserve previous runtime");
            if(!staging.renameTo(rootfs)) {previous.renameTo(rootfs); throw new IOException("Could not activate runtime");}
            TarExtractor.remove(previous); status="Runtime installed. Open runtime to continue.";
        } finally {TarExtractor.remove(staging);}
    }
    void download(String url,File target) throws Exception {
        download(url,target,text->status=text);
    }
    private static HttpURLConnection openDownload(String url) throws Exception {
        URL u=new URL(url); HttpURLConnection c=null;
        for(int redirect=0;redirect<6;redirect++) {
            if(!u.getProtocol().equals("https")) throw new IOException("HTTPS is required");
            c=(HttpURLConnection)u.openConnection(); c.setConnectTimeout(30000); c.setReadTimeout(60000);
            c.setInstanceFollowRedirects(false); c.setRequestProperty("User-Agent","TRASC-Server/0.1");
            int code=c.getResponseCode();
            if(code>=300 && code<400) {String location=c.getHeaderField("Location"); c.disconnect(); u=new URL(u,location); continue;}
            if(code!=200) {c.disconnect(); throw new IOException("Download returned HTTP "+code+". Use the matching offline runtime archive if unavailable.");}
            return c;
        }
        throw new IOException("Too many download redirects");
    }
    void download(String url,File target,SessionArchive.Progress progress) throws Exception {
        HttpURLConnection c=openDownload(url);
        try {
            long size=c.getContentLengthLong(), done=0;
            if(size>home.getUsableSpace()-512L*1024*1024) throw new IOException("Not enough storage for download");
            try(InputStream in=c.getInputStream(); OutputStream out=new FileOutputStream(target)) {
                byte[] b=new byte[1024*1024]; int n;
                while((n=in.read(b))!=-1) {done+=n; if(done>4L*1024*1024*1024) throw new IOException("Runtime archive is too large"); out.write(b,0,n); progress.update("Downloading runtime · "+(done/1048576)+" MB");}
            }
        } finally {c.disconnect();}
    }
    static String sha256(File file) throws Exception {
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)){byte[] b=new byte[1024*1024]; int n; while((n=in.read(b))!=-1)digest.update(b,0,n);}
        return hex(digest.digest());
    }
    static String hex(byte[] bytes) {StringBuilder b=new StringBuilder(); for(byte x:bytes)b.append(String.format(Locale.ROOT,"%02x",x&255)); return b.toString();}
    static void write(File file,String text) throws IOException {file.getParentFile().mkdirs(); try(OutputStream out=new FileOutputStream(file)){out.write(text.getBytes(StandardCharsets.UTF_8));}}
    static void copy(InputStream in,File file) throws IOException {
        file.getParentFile().mkdirs();
        try(OutputStream out=new FileOutputStream(file)){byte[] b=new byte[1024*1024]; int n; while((n=in.read(b))!=-1){if(file.getParentFile().getUsableSpace()<n+67108864L)throw new IOException("Storage is full"); out.write(b,0,n);}}
    }
    static String readText(InputStream in,int limit) throws IOException {
        ByteArrayOutputStream out=new ByteArrayOutputStream(); byte[] b=new byte[8192]; int n;
        while((n=in.read(b))!=-1){if(out.size()+n>limit)throw new IOException("Response is too large");out.write(b,0,n);}
        return out.toString("UTF-8");
    }
}
