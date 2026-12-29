package io.github.russianranger.trasc;

import android.content.Context;
import org.json.JSONObject;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** Independent client rootfs and Wine prefix; server packages/database are never changed. */
final class ClientRuntime {
    private static ClientRuntime instance;
    static synchronized ClientRuntime get(Context context){if(instance==null)instance=new ClientRuntime(context.getApplicationContext());return instance;}
    static final String RELEASE="https://github.com/Russianranger/trasc-server-android/releases/download/client-runtime-v1/";
    final Context context;
    final RuntimeManager server;
    File root,client,prefix,run,tmp,directx;
    private ClientTransientPaths transientPaths;
    volatile boolean busy;
    volatile String status="Install the client runtime to try Wine and ROF2.";
    private volatile Process process;
    private volatile GraphicsBridge graphics;
    private volatile AudioBridge audio;
    ClientRuntime(Context context) {
        this.context=context;server=RuntimeManager.get(context);
        bindProfile(server.profiles.current());
    }
    void releaseIdleResources()throws Exception {
        if(graphics!=null){graphics.stop();graphics=null;}
        if(audio!=null){audio.close();audio=null;}
        recoverCameraAdapter();
    }
    synchronized void prepareFileChanges()throws Exception {
        if(busy||alive())throw new IOException("Stop the client before changing its files");
        recoverCameraAdapter();
    }
    void bindProfile(String profile) {
        process=null;graphics=null;audio=null;
        root=new File(server.work,"client/runtime");client=new File(server.work,"client/current");prefix=new File(server.work,"client/prefix");
        directx=new File(server.work,"client/directx");
        transientPaths=new ClientTransientPaths(server.profiles.base,profile);
        run=transientPaths.run;tmp=transientPaths.tmp;
        status="Client stopped. Install or start this profile’s client runtime.";
    }
    boolean installed(){return new File(root,"etc/trasc-client-runtime.json").isFile();}
    private boolean takp(){return "takp".equals(server.profiles.activeFamily());}
    private String clientKind(){return server.profiles.clientKind(server.profiles.current());}
    private boolean alternateClient(){return "hailstone".equals(clientKind())||"tob".equals(clientKind());}
    private File cacheFile(String name)throws IOException {
        File directory=new File(context.getCacheDir(),server.profiles.current()+"-client");
        if(!directory.isDirectory()&&!directory.mkdirs())throw new IOException("Could not prepare client download directory");
        return new File(directory,name);
    }
    boolean alive(){return (process!=null&&process.isAlive())||(graphics!=null&&graphics.alive());}
    File frameSocket(){return new File(run,"frames.sock");}
    File displaySocket(){return new File(run,"display.sock");}
    static JSONObject json(File file)throws Exception {
        if(file.length()>131072)throw new IOException("Client metadata exceeds limits");
        return new JSONObject(new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8));
    }
    JSONObject state()throws Exception {
        // The bridge holds this world's request lease while taking the snapshot.
        JSONObject result=new JSONObject().put("profile",server.profiles.current()).put("installed",installed()).put("alive",alive()).put("busy",busy).put("status",status).put("compatibility_warnings_enabled",context.getSharedPreferences("client-compatibility-warnings",Context.MODE_PRIVATE).getBoolean(server.profiles.current()+".enabled",true));
        File report=new File(run,"status.json");
        if(report.isFile())try{JSONObject info=json(report);result.put("launch",info);if(info.optBoolean("compiler"))result.put("status",info.optString("message",status));}catch(Exception ignored){}
        File options=new File(server.work,"client/launch-options.json");
        if(options.isFile())try{result.put("launch_options",json(options));}catch(Exception ignored){}
        result.put("directx_installed",takp()?DirectXInstaller.installedTakp(directx):DirectXInstaller.installed(directx));
        result.put("client_type",clientKind());
        result.put("display_ready",alive()&&displaySocket().exists());
        return result;
    }
    private void begin()throws IOException {
        server.requireRecovered();
        synchronized(server) {
            if(busy||server.sessionBusy||server.installing||SafLonImport.busy())throw new IOException("Finish the current runtime/session operation first");
            busy=true;
        }
    }
    synchronized JSONObject installOnline()throws Exception {
        File archive=cacheFile("client-runtime.tar.gz"),manifest=cacheFile("client-runtime-manifest.json");begin();
        try {
            if(alive())throw new IOException("Stop the client before changing its runtime");
            server.download(RELEASE+"client-runtime-manifest.json",manifest,text->status=text);
            JSONObject info=json(manifest);
            if(info.getInt("format")!=1||!info.getString("architecture").equals("arm64")||!info.getString("file").equals("client-runtime-arm64.tar.gz")||!info.getString("runtime").equals("client-1.0"))throw new IOException("Unsupported client runtime manifest");
            server.download(RELEASE+"client-runtime-arm64.tar.gz",archive,text->status=text);
            status="Verifying client runtime…";
            if(!RuntimeManager.sha256(archive).equalsIgnoreCase(info.getString("sha256")))throw new IOException("Client runtime checksum failed; download again");
            activate(archive);return state();
        } catch(Exception e){status=e.getMessage();server.recordFailure("client_runtime_install",e);throw e;}
        finally {busy=false;archive.delete();manifest.delete();}
    }
    synchronized JSONObject installOffline(File archive)throws Exception {
        begin();try{if(alive())throw new IOException("Stop the client before changing its runtime");activate(archive);return state();}
        catch(Exception e){status=e.getMessage();server.recordFailure("client_runtime_install",e);throw e;}
        finally{busy=false;}
    }
    private void activate(File archive)throws Exception {
        File staging=new File(server.home,"client-runtime-install"),previous=new File(server.work,"client/runtime-previous");
        // Recover an interrupted swap before removing any prior installation.
        if(!root.exists()&&previous.exists()&&!previous.renameTo(root))throw new IOException("Could not recover the previous client runtime");
        TarExtractor.remove(staging);staging.mkdirs();
        try {
            TarExtractor.extract(archive,staging,n->status="Unpacking client runtime · "+n+" files");
            JSONObject marker=json(new File(staging,"etc/trasc-client-runtime.json"));
            if(marker.getInt("format")!=1||!marker.getString("architecture").equals("arm64")||!marker.getString("runtime").equals("client-1.0"))throw new IOException("Choose the TRASC client runtime archive");
            for(String file:new String[]{"usr/bin/python3.11","usr/bin/Xtigervnc","usr/local/bin/box64","opt/wine/bin/wine","opt/wine/bin/wineserver"})
                if(!new File(staging,file).isFile())throw new IOException("Client runtime is incomplete: "+file);
            root.getParentFile().mkdirs();TarExtractor.remove(previous);
            if(root.exists()&&!root.renameTo(previous))throw new IOException("Could not preserve the previous client runtime");
            if(!staging.renameTo(root)){if(previous.exists())previous.renameTo(root);throw new IOException("Could not activate the client runtime");}
            TarExtractor.remove(previous);status=alternateClient()?"Client runtime installed. Check client compatibility in this world.":"Client runtime installed. Try Wine desktop, then launch "+(takp()?"TAKP":"ROF2")+".";
        } finally {TarExtractor.remove(staging);}
    }
    synchronized JSONObject installDirectX(File offline)throws Exception {
        File archive=offline==null?cacheFile("directx_Jun2010_redist.exe"):offline;begin();
        try {
            if(alternateClient())throw new IOException("This client does not use the legacy DirectX helpers");
            if(alive())throw new IOException("Stop the client before installing DirectX model helpers");
            if(offline==null)server.download(DirectXInstaller.URL,archive,text->status="DirectX helpers: "+text);
            status="Verifying and extracting DirectX model helpers…";
            File extractor=new File(context.getApplicationInfo().nativeLibraryDir,"libcabextract.so");
            DirectXInstaller.install(archive,directx,extractor,new File(server.work,"logs/client-directx.log"));
            status=takp()?"TAKP DirectX D3D8 wrapper helper installed.":"DirectX model helpers installed. Launch ROF2 with model helpers enabled.";
            return state();
        } catch(Exception e){status=e.getMessage();server.recordFailure("client_directx_install",e);throw e;}
        finally {busy=false;if(offline==null)archive.delete();}
    }
    synchronized JSONObject start(JSONObject options)throws Exception {
        server.requireRecovered();
        begin();boolean started=false,compilerLease=false,clientLease=false;
        try {
            Map<String,Object> profileOptions=ClientProfilePolicy.overrides(server.profiles.activeFamily(),options.optString("mode","client"));
            if(!profileOptions.isEmpty()) {
                options=new JSONObject(options.toString());
                for(Map.Entry<String,Object> option:profileOptions.entrySet())options.put(option.getKey(),option.getValue());
            }
            String kind=clientKind();
            boolean alternate=alternateClient();
            if("tob".equals(kind))throw new IOException("The Outer Brood can be inspected. Launch needs a verified ToB login server, world protocol and DirectX 11 runtime.");
            if(!"compiler".equals(options.optString("mode"))&&
                    Arrays.asList("staged","resume","blocked").contains(server.initialHint().optString("state")))
                throw new IOException("Finish Build Initial World in Setup before launching the client.");
            if(alternate&&!"client".equals(options.optString("mode","client")))throw new IOException("Choose Launch client for Project Hailstone");
            if(alive())throw new IOException("Client is already open. View it or stop it before another launch.");
            recoverCameraAdapter();
            File uiRecovery=new File(server.work,"run/client-ui-import.json");
            if(uiRecovery.exists()||java.nio.file.Files.isSymbolicLink(uiRecovery.toPath()))
                throw new IOException("Open the server runtime to finish UI import recovery before launching the client.");
            if(graphics!=null){graphics.stop();graphics=null;}
            if(audio!=null){audio.close();audio=null;}
            if(!installed())throw new IOException("Install the separate client runtime first");
            if(!alternate)DirectXInstaller.recover(directx);
            if(server.alive()) {
                JSONObject response=server.request("state",new JSONObject());
                if(!response.getBoolean("ok"))throw new IOException(response.optString("error"));
                org.json.JSONArray jobs=response.getJSONObject("result").getJSONArray("jobs");
                for(int i=0;i<jobs.length();i++) {
                    JSONObject job=jobs.getJSONObject(i);
                    if(Arrays.asList("initial_world","world_update","world_restore","setup_scan","setup_plan","setup_run","client_settings_save","client_host_save","client_host_restore","client_4gb_apply","client_4gb_restore","client_4gb_download","client_spellbook_apply","client_spellbook_restore","import_client_zip","import_client_ui","activate_client_ui","restore_client_ui","prepare_client","export_client","apply_spell_test","restore_spell_test","client_addons_copy","client_dll_deploy","client_dll_sdk","client_dll_download","set_takp_skeletons","source_update_preview","source_update_apply","build_update","deploy_update","era_apply","era_restore","bots_generate","bots_socials_install","bots_socials_restore","bots_storage_enable","opcode_apply","opcode_restore","quest_sync_apply","lon_data_apply","custom_deployment_recover").contains(job.optString("operation"))&&Arrays.asList("queued","running").contains(job.optString("status")))
                        throw new IOException("Wait for client file changes to finish before launching");
                }
            }
            RuntimeManager.write(new File(server.work,"run/client-active.json"),new JSONObject().put("pid",android.os.Process.myPid()).toString());clientLease=true;
            String mode=options.optString("mode","client"),resolution=options.optString("resolution","800x600"),renderer=alternate?"turnip":options.optString("renderer","software");
            String cpuProfile=options.optString("cpu_profile",takp()?"accurate":"balanced");
            String npcRendering=options.optString("npc_rendering","compatibility");
            String boatMode=options.optString("boat_mode","off");
            if(!Arrays.asList("off","profile").contains(boatMode))throw new IOException("Unsupported boat option");
            String particleMode=options.optString("particle_mode","off");
            if(!Arrays.asList("off","profile","repair").contains(particleMode))throw new IOException("Unsupported particle option");
            String presentation=options.optString("presentation_mode","rfb");
            int displayFps=options.optInt("display_fps",30);
            if(!Arrays.asList("rfb","native_surface").contains(presentation)||(displayFps!=30&&displayFps!=60))throw new IOException("Unsupported display presentation option");
            String turnipDriver=options.optString("turnip_driver","24.3.4");
            if(!Arrays.asList("24.3.4","26.0.0").contains(turnipDriver))throw new IOException("Unsupported Turnip driver");
            if(!Arrays.asList("standard","compatibility","compatibility_042","direct_043").contains(npcRendering))throw new IOException("Unsupported NPC rendering mode");
            if(!Arrays.asList("balanced","compatibility","accurate").contains(cpuProfile))throw new IOException("Unsupported CPU profile");
            String runtimeMode=options.optString("runtime_mode","auto");
            if(!Arrays.asList("auto","compatibility").contains(runtimeMode))throw new IOException("Unsupported runtime mode");
            String graphicsThreading=options.optString("graphics_threading","multi");
            if(!Arrays.asList("multi","single","opengl_worker").contains(graphicsThreading))throw new IOException("Unsupported graphics threading");
            String cpuAffinity=options.optString("cpu_affinity","available");
            if(!Arrays.asList("available","game").contains(cpuAffinity))throw new IOException("Unsupported CPU affinity");
            if(!Arrays.asList("software","virgl","turnip").contains(renderer))throw new IOException("Unsupported graphics option");
            if(!Arrays.asList("desktop","client","compiler").contains(mode)||!Arrays.asList("640x480","800x600","960x540","1024x768","1280x720").contains(resolution))throw new IOException("Unsupported client launch option");
            if(mode.equals("compiler")) {
                if(!server.alive())throw new IOException("Open the server runtime before compiling");
                JSONObject state=server.request("state",new JSONObject()).getJSONObject("result");
                if(state.optBoolean("running"))throw new IOException("Stop the server before compiling the DLL");
                org.json.JSONArray jobs=state.getJSONArray("jobs");
                for(int i=0;i<jobs.length();i++)if(Arrays.asList("queued","running").contains(jobs.getJSONObject(i).optString("status")))
                    throw new IOException("Finish the current server operation before compiling");
                if(!new File(server.work,"client/toolchain/bin/cl.exe").isFile())throw new IOException("Download or import the Microsoft toolchain first");
                RuntimeManager.write(new File(server.work,"run/client-dll-building.json"),new JSONObject().put("pid",android.os.Process.myPid()).toString());compilerLease=true;
            }
            File sessionPrefix=mode.equals("compiler")?new File(server.work,"client/compiler-prefix"):prefix;
            if(mode.equals("client")&&takp()&&!DirectXInstaller.installedTakp(directx))throw new IOException("Install DirectX helpers in the Client tab first. TAKP's D3D8 wrapper requires x86 D3DX9_43.");
            if(mode.equals("client")&&!alternate&&!takp()&&options.optBoolean("native_d3dx",true)&&!DirectXInstaller.installed(directx))throw new IOException("Install DirectX model helpers in the Client tab first, or disable model helpers for a Wine comparison");
            if(mode.equals("client")&&!new File(client,"trasc-client.json").isFile())throw new IOException("Import your "+(alternate?"Project Hailstone":takp()?"complete TAKP":"ROF2")+" client ZIP first");
            if(mode.equals("client")&&takp()) {
                JSONObject metadata=json(new File(client,"trasc-client.json"));
                if(!"takp".equals(metadata.optString("client_type")))throw new IOException("Import a complete TAKP 2.1/2.2 client ZIP into TAKP World");
                if(!metadata.optBoolean("prepared"))throw new IOException("Prepare the TAKP client for your local login server before launching");
            }
            JSONObject metadata=mode.equals("client")?json(new File(client,"trasc-client.json")):new JSONObject();
            if(alternate) {
                if(!kind.equals(metadata.optString("client_kind")))throw new IOException("Import a Project Hailstone client into this world first");
                if(!"pe".equals(metadata.optString("format"))||!"x86_64".equals(metadata.optString("architecture")))
                    throw new IOException("This runtime runs the Windows x64 Hailstone package. The native Linux ARM64 package requires a newer Linux runtime.");
                if(!metadata.optBoolean("prepared"))throw new IOException("Prepare the Hailstone game assets and local login in the Client tab before launching");
            }
            String executable=mode.equals("client")?metadata.getString("executable"):"";
            if(executable.contains("/")||executable.contains("\\"))throw new IOException("Invalid client executable path");
            if(options.optBoolean("repair_prefix",false)) {
                if(!mode.equals("desktop"))throw new IOException("Repair the Wine prefix in desktop mode first");
                File saved=ClientPrefix.preserve(prefix);
                RuntimeManager.write(new File(server.work,"logs/client-prefix-repair.json"),new JSONObject().put("created_utc",java.time.Instant.now().toString()).put("previous_prefix",saved==null?"none":server.work.toPath().relativize(saved.toPath()).toString()).toString(2));
            }
            transientPaths.prepare();sessionPrefix.mkdirs();client.mkdirs();
            File presentationLog=new File(server.work,"logs/client-presentation.log");
            LogRetention.rotate(presentationLog);
            JSONObject request=new JSONObject().put("profile",server.profiles.activeFamily()).put("instance_id",server.profiles.current()).put("mode",mode).put("resolution",resolution).put("executable",executable).put("native_dinput8",!alternate&&options.optBoolean("native_dinput8",true))
                .put("diagnostic_logging",options.optBoolean("diagnostic_logging",false)).put("native_d3dx",!alternate&&mode.equals("client")&&options.optBoolean("native_d3dx",true)).put("renderer",renderer).put("cpu_profile",cpuProfile);
            request.put("client_kind",kind);
            if(alternate) {
                File settings=new File(server.work,"settings.json");
                int port=settings.isFile()?json(settings).optInt("login_port",5999):5999;
                request.put("asset_dir",metadata.getString("asset_dir")).put("login_port",port);
            }
            request.put("runtime_mode",runtimeMode).put("storage",new JSONObject().put("kind","app_private_internal")
                .put("android_directory",client.getCanonicalPath()).put("windows_drive","D:").put("shared_storage",false));
            request.put("transient_storage",new JSONObject().put("profile",server.profiles.current())
                .put("android_tmp_directory",tmp.getAbsolutePath()).put("android_session_directory",run.getAbsolutePath())
                .put("android_tmp_canonical_directory",tmp.getCanonicalPath())
                .put("wine_socket_path_upper_bound_bytes",ClientTransientPaths.bytes(new File(tmp.getCanonicalPath()+ClientTransientPaths.WINE_SOCKET_SUFFIX)))
                .put("proot_socket_path_max_bytes",ClientTransientPaths.bytes(new File(tmp.getCanonicalPath()+ClientTransientPaths.PROOT_SOCKET_SUFFIX))));
            request.put("graphics_threading",graphicsThreading).put("cpu_affinity",cpuAffinity).put("fullscreen",mode.equals("client")&&options.optBoolean("fullscreen",true));
            request.put("npc_rendering",npcRendering).put("audio",options.optBoolean("audio",true)).put("sound_diagnostics",options.optBoolean("sound_diagnostics",false));
            request.put("dxvk_hud",options.optBoolean("dxvk_hud",true));
            request.put("mouse_warp",options.optBoolean("mouse_warp",false));
            request.put("reduce_load_pauses",options.optBoolean("reduce_load_pauses",false));
            request.put("fast_spell_parse",options.optBoolean("fast_spell_parse",false));
            request.put("name_sky_compatibility",options.optBoolean("name_sky_compatibility",false));
            request.put("boat_mode",mode.equals("client")?boatMode:"off");
            request.put("particle_mode",mode.equals("client")?particleMode:"off");
            request.put("turnip_driver",turnipDriver).put("presentation_mode",presentation).put("display_fps",displayFps);
            File spellJournal=new File(server.work,"backups/client-spell-test/current.json");
            if(!alternate&&!takp()&&spellJournal.exists())request.put("spell_test",json(spellJournal));
            RuntimeManager.write(new File(run,"request.json"),request.toString());
            File backend=new File(server.home,"client-backend");backend.mkdirs();
            for(String name:new String[]{"client_runner.py","client_identity.py","custom_deployment.py","client_connection.py","client_spellbook.py","takp_client.py","takp_skeletons.py","managed_content.py","client_mouse.py","traditional_camera.py","trasc-camera-dinput8.dll","traditional-camera-bundle.json","client_presentation.py","log_retention.py","client_display.py","client_xauthority.py","client_metrics.py","client_spells.py","client_vulkan.py","client_audio.py","libasound_module_pcm_trasc.so","audio-bundle.json","graphics_probe.py","runtime_probe.py","wined3d.dll","wined3d-patch.json","wineserver","wineserver-patch.json"})
                try(InputStream in=context.getAssets().open(name)){RuntimeManager.copy(in,new File(backend,name));}
            if(takp()) {
                try(InputStream in=context.getAssets().open("takp_input_diagnostics.py")){RuntimeManager.copy(in,new File(backend,"takp_input_diagnostics.py"));}
                try(InputStream in=context.getAssets().open("takp_focus.py")){RuntimeManager.copy(in,new File(backend,"takp_focus.py"));}
                try(InputStream in=context.getAssets().open("takp_window_diagnostics.py")){RuntimeManager.copy(in,new File(backend,"takp_window_diagnostics.py"));}
                for(String name:new String[]{"takp-xinput-observe","takp-input-observer.json","takp-xinput-focus","takp-input-focus.json","takp-window-inspect","takp-window-inspector.json"})
                    try(InputStream in=context.getAssets().open("takp-input/"+name)){RuntimeManager.copy(in,new File(backend,name));}
                new File(backend,"takp-xinput-observe").setExecutable(true,true);
                new File(backend,"takp-xinput-focus").setExecutable(true,true);
                new File(backend,"takp-window-inspect").setExecutable(true,true);
                new File(backend,"takp-client").mkdirs();
                for(String name:new String[]{"bundle.json","d3d8.dll","eqgame.dll","eqw.dll"})
                    try(InputStream in=context.getAssets().open("takp-client/"+name)){RuntimeManager.copy(in,new File(backend,"takp-client/"+name));}
            }
            if(!new File(backend,"wineserver").setExecutable(true,true))throw new IOException("Could not prepare bundled Wine server");
            { // The same verified helper supplies relative input in both display modes.
                for(String name:new String[]{"x11-frame-bridge","presentation-bundle.json"})try(InputStream in=context.getAssets().open(name)){RuntimeManager.copy(in,new File(backend,name));}
                if(!new File(backend,"x11-frame-bridge").setExecutable(true,true))throw new IOException("Could not prepare native presentation helper");
            }
            if(renderer.equals("turnip")) {
                status="Preparing Turnip "+turnipDriver+(alternate?" for Hailstone…":" and DXVK…");
                for(String name:new String[]{"turnip.so","turnip-26.0.0.so","vulkan-probe","dxvk-d3d9.dll","vulkan-bundle.json"})
                    try(InputStream in=context.getAssets().open(name)){RuntimeManager.copy(in,new File(backend,name));}
                if(!new File(backend,"vulkan-probe").setExecutable(true,true))throw new IOException("Could not prepare Vulkan preflight executable");
            }
            RuntimeManager.write(new File(root,"etc/hosts"),"127.0.0.1 localhost\n::1 localhost\n");
            RuntimeManager.write(new File(root,"etc/resolv.conf"),"nameserver 1.1.1.1\nnameserver 8.8.8.8\n");
            directx.mkdirs();new File(root,"directx").mkdirs();
            File nativeDir=new File(context.getApplicationInfo().nativeLibraryDir);
            final SdClient linked;
            Path mountTable=run.toPath().resolve("sd-table");
            if(!mode.equals("compiler")&&Files.exists(client.toPath().resolve(SdClient.INDEX),LinkOption.NOFOLLOW_LINKS)){
                if(!SdStorage.enabled())throw new IOException("Grant All files access and relink the game in World storage.");
                status="Checking the linked game folder…";
                SdClient sd=new SdClient(server.work.toPath(),server.profiles.current(),n->{});
                if(!sd.read(sd.game))throw new IOException("Recheck the linked game folder.");
                SdClient.View view=sd.validate(sd.game,false,mountTable);
                linked=view.count==0?null:sd;
                if(linked!=null){
                    request.getJSONObject("storage").put("kind","linked_assets").put("assets",view.count)
                        .put("bytes",view.size).put("sample",view.sample).put("sha256",view.sha).put("size",view.sampleSize);
                }
            }else linked=null;
            List<String> command=new ArrayList<>(Arrays.asList(new File(nativeDir,linked==null?"libproot.so":"libproot-sd.so").getPath(),"--kill-on-exit","--sysvipc","-0","-r",root.getPath(),
                "-b",new File(backend,"wineserver").getPath()+":/opt/wine/bin/wineserver",
                "-b",new File(backend,"wined3d.dll").getPath()+":/opt/wine/lib/wine/i386-windows/wined3d.dll","-b","/dev","-b","/proc","-b","/sys","-b",directx.getPath()+":/directx","-b",client.getPath()+":/client","-b",sessionPrefix.getPath()+":/prefix","-b",run.getPath()+":/session",
                "-b",new File(server.work,"logs").getPath()+":/logs","-b",backend.getPath()+":/opt/trasc-client","-b",tmp.getPath()+":/tmp",
                "-w","/client","/usr/bin/env","-i","HOME=/root","USER=root","PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "LANG=C.UTF-8","TMPDIR=/tmp","PYTHONUNBUFFERED=1","/usr/bin/python3",mode.equals("compiler")?"/opt/trasc/client_compile_runner.py":"/opt/trasc-client/client_runner.py"));
            if(alternate&&metadata.getString("asset_dir").isEmpty()) {
                File assets=new File(server.work,"client/hailstone-assets");
                if(!Files.isDirectory(assets.toPath(),LinkOption.NOFOLLOW_LINKS))throw new IOException("Import the Hailstone game assets in the Client tab");
                File mount=new File(root,"hailstone-assets");
                if(!mount.isDirectory()&&!mount.mkdir())throw new IOException("Could not prepare the Hailstone assets mount");
                command.addAll(1,Arrays.asList("-b",assets.getPath()+":/hailstone-assets"));
            }
            if(mode.equals("compiler"))command.addAll(1,Arrays.asList("-b",server.work.getPath()+":/work","-b",new File(server.home,"backend").getPath()+":/opt/trasc"));
            ProcessBuilder builder=new ProcessBuilder(command);
            if(linked!=null)builder.environment().put("TRASC_SD_TABLE",mountTable.toString());
            builder.environment().put("PROOT_LOADER",new File(nativeDir,linked==null?"libproot-loader.so":"libproot-sd-loader.so").getPath());
            builder.environment().put("PROOT_TMP_DIR",tmp.getPath());
            boolean accelerated=false;
            File probeLog=new File(server.work,"logs/client-runtime-probe.log");
            if(runtimeMode.equals("auto")) {
                status="Checking faster runtime file access…";
                List<String> probeCommand=new ArrayList<>(command);probeCommand.set(probeCommand.size()-1,"/opt/trasc-client/runtime_probe.py");
                accelerated=ProotAcceleration.preflight(probeCommand,builder.environment(),probeLog,20000);
            } else RuntimeManager.write(probeLog,"Compatibility runtime selected; accelerator preflight skipped.\n");
            ProotAcceleration.configure(builder.environment(),accelerated);
            request.put("runtime_acceleration",accelerated?"seccomp":"compatibility").put("runtime_probe_verified",accelerated);
            RuntimeManager.write(new File(run,"request.json"),request.toString());
            if(renderer.equals("virgl")) {
                status="Opening Android GPU driver…";
                LogRetention.rotate(new File(server.work,"logs/client-gpu.log"));
                graphics=GraphicsBridge.start(new File(nativeDir,"libvirgl-server.so"),new File(tmp,".virgl_test"),new File(server.work,"logs/client-gpu.log"));
            }
            if(request.getBoolean("audio"))audio=AudioBridge.start(context,new File(run,"audio.sock"),new File(server.work,"logs/client-audio.log"));
            File prootLog=new File(server.work,"logs/client-proot.log");
            LogRetention.rotate(prootLog);
            builder.redirectErrorStream(true);builder.redirectOutput(prootLog);
            process=builder.start();started=true;status="Starting client display and Wine…";
            if(mode.equals("client"))RuntimeManager.write(new File(server.work,"client/launch-options.json"),request.toString());
            final Process active=process;final GraphicsBridge bridge=graphics;final AudioBridge playback=audio;
            final File activeWork=server.work,activeRun=run;
            Thread monitor=new Thread(()->{
                try {
                    boolean tested=false;
                    while(active.isAlive()) {
                        if(!tested&&linked!=null&&new File(activeRun,"sd-game-running").isFile()){
                            try{linked.tested();tested=true;}catch(IOException ignored){}
                        }
                        if(bridge!=null&&!bridge.alive()) {
                            synchronized(ClientRuntime.this) {
                                if(process==active&&active.isAlive()) {
                                    RuntimeManager.write(new File(activeRun,"gpu-failed"),"GPU bridge exited\n");
                                    RuntimeManager.recordFailure(activeWork,"client_gpu",new IOException("GPU bridge exited; see client-gpu.log. Choose Software graphics to compare."));
                                }
                            }
                            break;
                        }
                        if(active.waitFor(1,TimeUnit.SECONDS))break;
                    }
                    active.waitFor();
                    synchronized(ClientRuntime.this){if(bridge!=null&&graphics==bridge){bridge.stop();graphics=null;}if(playback!=null&&audio==playback){playback.close();audio=null;}if(process==active){new File(activeWork,"run/client-active.json").delete();recoverCameraAdapter();}}
                } catch(Exception e){RuntimeManager.recordFailure(activeWork,"client_gpu_cleanup",e);}
            },"client-graphics-lifecycle");monitor.setDaemon(true);monitor.start();
            for(int i=0;i<200;i++) {
                File report=new File(run,"status.json");
                if(report.isFile()){JSONObject info=json(report);if(info.optString("phase").equals("error"))throw new IOException(info.optString("error"));}
                if(!process.isAlive())throw new IOException("Client runtime exited. See client-runtime.log and client-wine.log.");
                if(displaySocket().exists()&&(!presentation.equals("native_surface")||mode.equals("compiler")||(report.isFile()&&json(report).has("presentation_active")))){status=mode.equals("compiler")?"Microsoft DLL compilation running. See client-compiler.log; Stop client cancels.":"Client display open. Wine may take a minute to prepare its first prefix.";return state();}
                Thread.sleep(100);
            }
            throw new IOException("Client display startup timed out; export Logs");
        } catch(Exception e){
            server.recordFailure("client_start",e);
            try {
                if(started&&alive())stop();
                else {if(graphics!=null){graphics.stop();graphics=null;}if(audio!=null){audio.close();audio=null;}recoverCameraAdapter();}
            } catch(Exception cleanup){e.addSuppressed(cleanup);server.recordFailure("client_camera_restore",cleanup);}
            status=e.getMessage();if(compilerLease)new File(server.work,"run/client-dll-building.json").delete();if(clientLease&&!alive())new File(server.work,"run/client-active.json").delete();throw e;
        }
        finally {busy=false;}
    }
    synchronized void stop()throws Exception {
        Process active=process;
        if(active!=null&&active.isAlive()) {
            status="Stopping Wine and the client display…";run.mkdirs();RuntimeManager.write(new File(run,"stop"),"stop\n");
            if(!active.waitFor(25,TimeUnit.SECONDS)){active.destroy();if(!active.waitFor(5,TimeUnit.SECONDS)){active.destroyForcibly();if(!active.waitFor(5,TimeUnit.SECONDS))throw new IOException("Client runtime did not stop; wait before backing up");}}
        }
        if(graphics!=null){graphics.stop();graphics=null;}
        if(audio!=null){audio.close();audio=null;}
        new File(server.work,"run/client-dll-building.json").delete();
        new File(server.work,"run/client-active.json").delete();
        process=null;recoverCameraAdapter();status="Client stopped. Server runtime is managed separately.";
    }

    /** Finish interrupted proxy restoration before imports, backups or profile changes. */
    private void recoverCameraAdapter()throws Exception {
        if(takp()||alternateClient())return;
        File journal=new File(client,".trasc-camera-adapter");
        if(!Files.exists(journal.toPath(),LinkOption.NOFOLLOW_LINKS))return;
        if(Files.isSymbolicLink(journal.toPath())||!Files.isDirectory(journal.toPath(),LinkOption.NOFOLLOW_LINKS))
            throw new IOException("Camera adapter recovery directory needs attention");
        if(!Files.exists(new File(journal,"current.json").toPath(),LinkOption.NOFOLLOW_LINKS)
            &&!Files.exists(new File(journal,"original.dll").toPath(),LinkOption.NOFOLLOW_LINKS))return;
        if(alive())throw new IOException("Stop the client before restoring its camera adapter");
        if(!installed())throw new IOException("The installed client runtime is needed to restore the camera adapter");
        File backend=new File(server.home,"client-backend");backend.mkdirs();tmp.mkdirs();
        try(InputStream in=context.getAssets().open("traditional_camera.py")) {
            RuntimeManager.copy(in,new File(backend,"traditional_camera.py"));
        }
        File nativeDir=new File(context.getApplicationInfo().nativeLibraryDir);
        List<String> command=Arrays.asList(new File(nativeDir,"libproot.so").getPath(),"--kill-on-exit","-0","-r",root.getPath(),
            "-b","/dev","-b","/proc","-b",client.getPath()+":/client","-b",backend.getPath()+":/opt/trasc",
            "-b",tmp.getPath()+":/tmp","-w","/client","/usr/bin/python3","/opt/trasc/traditional_camera.py","restore","/client");
        ProcessBuilder builder=new ProcessBuilder(command);Map<String,String> environment=builder.environment();environment.clear();
        environment.put("PATH","/usr/bin:/bin");environment.put("LANG","C.UTF-8");environment.put("HOME","/root");
        environment.put("PROOT_LOADER",new File(nativeDir,"libproot-loader.so").getPath());
        environment.put("PROOT_TMP_DIR",tmp.getPath());environment.put("PROOT_NO_SECCOMP","1");
        File log=new File(server.work,"logs/traditional-camera-recovery.log");log.getParentFile().mkdirs();LogRetention.rotate(log);
        builder.redirectErrorStream(true);builder.redirectOutput(log);
        Process recovery=builder.start();recovery.getOutputStream().close();
        if(!recovery.waitFor(15,TimeUnit.SECONDS)) {
            recovery.destroyForcibly();recovery.waitFor(5,TimeUnit.SECONDS);
            throw new IOException("Camera adapter restoration timed out; see traditional-camera-recovery.log");
        }
        if(recovery.exitValue()!=0)throw new IOException("Camera adapter restoration needs attention; see traditional-camera-recovery.log");
    }
}
