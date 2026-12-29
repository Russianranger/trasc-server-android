package io.github.russianranger.trasc;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.webkit.*;
import org.json.JSONObject;
import java.io.*;
import java.util.concurrent.*;
import java.util.Arrays;

public final class MainActivity extends Activity {
    private WebView web;
    private ManagementChromeClient managementChrome;
    private final ClientCompatibilityReview compatibilityReview=new ClientCompatibilityReview();
    private volatile boolean activityResumed;
    private RuntimeManager runtime;
    private ControllerManager controller;
    private LauncherController launcherController;
    private volatile boolean launcherMenuSuspended;
    private android.hardware.input.InputManager launcherInputManager;
    private final android.hardware.input.InputManager.InputDeviceListener launcherDevices=new android.hardware.input.InputManager.InputDeviceListener(){
        public void onInputDeviceAdded(int id){}
        public void onInputDeviceChanged(int id){if(launcherController!=null)launcherController.deviceUnavailable(id);}
        public void onInputDeviceRemoved(int id){if(launcherController!=null)launcherController.deviceUnavailable(id);}
    };
    private String controllerProfile,controllerActivation;
    private ClientRuntime clientRuntime;
    private final ExecutorService tasks=Executors.newFixedThreadPool(3);
    private volatile InitialSource initialSource;
    private final SdStorage sdStorage=new SdStorage();
    private static final int SD_ACCESS=12;
    private String pickerId,pickerKind,exportPath;
    private boolean pickerGuided;
    private JSONObject pickerLauncher;
    private WorldProfiles.Lease pickerLease;
    private static final int IMPORT=10,EXPORT=11;
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);runtime=RuntimeManager.get(this);clientRuntime=ClientRuntime.get(this);
        getWindow().setStatusBarColor(0xff10191c); getWindow().setNavigationBarColor(0xff10191c);
        web=new WebView(this);
        // The page draws a ring on the selected control. Android's default
        // highlight would paint over the entire focusable launcher WebView.
        web.setDefaultFocusHighlightEnabled(false);
        setContentView(web);
        controller=createController();
        launcherController=new LauncherController(command->{
            if(web!=null&&!isDestroyed()&&hasWindowFocus()&&!launcherMenuSuspended&&!controller.active())
                web.evaluateJavascript("window.launcherMenuController && window.launcherMenuController.command("+JSONObject.quote(command)+")",null);
        });
        launcherInputManager=(android.hardware.input.InputManager)getSystemService(INPUT_SERVICE);
        launcherInputManager.registerInputDeviceListener(launcherDevices,null);
        WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.addJavascriptInterface(new Bridge(),"Trasc");
        managementChrome=new ManagementChromeClient();web.setWebChromeClient(managementChrome);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean onRenderProcessGone(WebView view,RenderProcessGoneDetail detail){
                runtime.recordFailure("management_display",new IOException("WebView renderer exited: crashed="+detail.didCrash()+" priority="+detail.rendererPriorityAtExit()));
                managementChrome.cancelPending();compatibilityReview.cancelPending();
                web=null;controller.capture(false);
                if(launcherController!=null)launcherController.reset();
                android.view.ViewParent parent=view.getParent();if(parent instanceof android.view.ViewGroup)((android.view.ViewGroup)parent).removeView(view);
                view.destroy();
                android.widget.Button reopen=new android.widget.Button(MainActivity.this);
                reopen.setText("Management screen stopped. Tap to reopen.");reopen.setOnClickListener(v->recreate());setContentView(reopen);
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest request){
                Uri uri=request.getUrl();
                if("https".equals(uri.getScheme())&&"app.trasc.local".equals(uri.getHost())){
                    String path=uri.getPath();if(path==null||path.equals("/"))path="/index.html";
                    if(!path.matches("/[a-zA-Z0-9_.-]+"))return blocked();
                    try {String mime=path.endsWith(".js")?"application/javascript":path.endsWith(".css")?"text/css":path.endsWith(".svg")?"image/svg+xml":path.endsWith(".webp")?"image/webp":path.endsWith(".ttf")?"font/ttf":"text/html";
                        WebResourceResponse response=new WebResourceResponse(mime,"UTF-8",getAssets().open("ui"+path));
                        java.util.Map<String,String> headers=new java.util.HashMap<>();
                        headers.put("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'none'; base-uri 'none'; form-action 'none'");
                        response.setResponseHeaders(headers);return response;
                    }catch(IOException e){return blocked();}
                }
                return blocked();
            }
            private WebResourceResponse blocked(){return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));}
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return !r.getUrl().toString().equals("https://app.trasc.local/index.html");}
        });
        web.loadUrl("https://app.trasc.local/index.html");
        if(android.os.Build.VERSION.SDK_INT>=33)requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},20);
    }
    /** WebView otherwise suppresses window.confirm and immediately returns false. */
    private final class ManagementChromeClient extends WebChromeClient {
        private AlertDialog dialog;
        private JsResult pending;
        private boolean allowed(WebView view,String url){
            return activityResumed&&!isFinishing()&&!isDestroyed()&&view!=null&&view==web
                &&"https://app.trasc.local/index.html".equals(url)
                &&"https://app.trasc.local/index.html".equals(view.getUrl());
        }
        @Override public boolean onJsConfirm(WebView view,String url,String message,JsResult result){
            if(!allowed(view,url)||pending!=null){result.cancel();return true;}
            final String profile=runtime.profiles.current();
            pending=result;
            try {
                dialog=new AlertDialog.Builder(MainActivity.this)
                    .setTitle(runtime.profiles.displayName(profile)+" — Confirm action")
                    .setMessage(message)
                    .setPositiveButton("Continue",(ignored,which)->resolve(result,allowed(view,url)&&profile.equals(runtime.profiles.current())))
                    .setNegativeButton(android.R.string.cancel,(ignored,which)->resolve(result,false))
                    .setOnCancelListener(ignored->resolve(result,false))
                    .create();
                dialog.setOnDismissListener(ignored->resolve(result,false));
                dialog.setOnKeyListener((ignored,key,event)->{
                    if(key==KeyEvent.KEYCODE_BUTTON_B||key==KeyEvent.KEYCODE_BACK){
                        if(event.getAction()==KeyEvent.ACTION_UP)cancelPending();
                        return true;
                    }
                    if(key==KeyEvent.KEYCODE_BUTTON_A){
                        if(event.getAction()==KeyEvent.ACTION_UP&&dialog!=null){
                            android.view.View focused=dialog.getCurrentFocus();
                            if(focused==dialog.getButton(AlertDialog.BUTTON_POSITIVE)||focused==dialog.getButton(AlertDialog.BUTTON_NEGATIVE))focused.performClick();
                        }
                        return true;
                    }
                    return false;
                });
                dialog.show();
                // Opening a confirmation must never make a held controller A approve it.
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setFocusableInTouchMode(true);
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).requestFocus();
            }catch(RuntimeException error){cancelPending();runtime.recordFailure("management_confirmation",error);}
            return true;
        }
        private void resolve(JsResult result,boolean accepted){
            if(pending!=result)return;
            AlertDialog previous=dialog;dialog=null;pending=null;
            if(accepted)result.confirm();else result.cancel();
            if(previous!=null)previous.dismiss();
        }
        void cancelPending(){if(pending!=null)resolve(pending,false);}
    }
    // Read and save the same per-world settings used by the in-game gear menu.
    // The bridge holds a lease on this profile, even with both runtimes stopped.
    private JSONObject secondScreenSettings(String profile,JSONObject args)throws Exception {
        CompanionOptions options=new CompanionOptions(this,profile);
        String key=options.prefix;
        java.util.List<String> views=Arrays.asList(CompanionOptions.PAGES);
        if(args.has("enabled")||args.has("dark")||args.has("start")){
            if(!(args.opt("enabled") instanceof Boolean)||!(args.opt("dark") instanceof Boolean)||
                    !("last".equals(args.opt("start"))||views.contains(args.opt("start"))))
                throw new IOException("Choose a valid second screen style and starting view.");
            if(!options.store.edit().putBoolean(key+"enabled",args.getBoolean("enabled"))
                    .putBoolean(key+"dark",args.getBoolean("dark")).putString(key+"start",args.getString("start")).commit())
                throw new IOException("Could not save the second screen settings.");
        }
        String start=options.read("start","last");
        return new JSONObject().put("profile",profile).put("enabled",options.enabled())
            .put("dark",options.dark()).put("start",views.contains(start)?start:"last");
    }

    private boolean compatibilityWarningsEnabled(String profile){return getSharedPreferences("client-compatibility-warnings",MODE_PRIVATE).getBoolean(profile+".enabled",true);}
    private void compatibilityWarningsEnabled(String profile,boolean enabled){getSharedPreferences("client-compatibility-warnings",MODE_PRIVATE).edit().putBoolean(profile+".enabled",enabled).apply();}
    private boolean clientReviewAllowed(String profile){return activityResumed&&!isFinishing()&&!isDestroyed()&&web!=null&&profile.equals(runtime.profiles.current());}
    /** Compatibility is advisory. Continue always retains the user's existing launch path. */
    private boolean reviewClientLaunch(String profile,JSONObject args)throws Exception {
        if(!"custom".equals(runtime.profiles.family(profile))||!"rof2".equals(runtime.profiles.clientKind(profile))||!"client".equals(args.optString("mode","client"))||!compatibilityWarningsEnabled(profile)||!runtime.alive())return true;
        String warning;
        try {
            JSONObject response=runtime.request("client_spellbook_preflight",new JSONObject(args.toString()).put("__profile",profile));
            if(!response.optBoolean("ok"))throw new IOException(response.optString("error","Compatibility inspection could not finish."));
            JSONObject result=response.getJSONObject("result");
            if(!result.optBoolean("requires_confirmation",false)&&result.optBoolean("allowed",true))return true;
            warning=result.optString("message","The client and server may have incompatible spellbook settings.");
        }catch(Exception error){warning="Compatibility could not be checked: "+(error.getMessage()==null?error.toString():error.getMessage());}
        return compatibilityReview.confirm(profile,warning+"\n\nYou can continue launching the client with its current files.");
    }
    private final class ClientCompatibilityReview {
        private AlertDialog dialog;
        private CompletableFuture<Boolean> pending;
        boolean confirm(String profile,String message)throws Exception {
            CompletableFuture<Boolean> request=new CompletableFuture<>();
            runOnUiThread(()->show(profile,message,request));
            try{return request.get();}
            catch(InterruptedException interrupted){request.complete(false);runOnUiThread(()->resolve(request,false,null,profile));Thread.currentThread().interrupt();return false;}
        }
        private void show(String profile,String message,CompletableFuture<Boolean> request){
            if(request.isDone()||pending!=null||!clientReviewAllowed(profile)){request.complete(false);return;}
            pending=request;
            try {
                android.widget.CheckBox suppress=new android.widget.CheckBox(MainActivity.this);
                suppress.setText("Don't warn again");suppress.setChecked(false);
                if(launcherController!=null)launcherController.reset();
                dialog=new AlertDialog.Builder(MainActivity.this)
                    .setTitle(runtime.profiles.displayName(profile)+" — Client compatibility warning")
                    .setMessage(message).setView(suppress)
                    .setPositiveButton("Continue",(ignored,which)->resolve(request,clientReviewAllowed(profile),suppress,profile))
                    .setNegativeButton(android.R.string.cancel,(ignored,which)->resolve(request,false,null,profile))
                    .setOnCancelListener(ignored->resolve(request,false,null,profile)).create();
                dialog.setOnDismissListener(ignored->resolve(request,false,null,profile));
                dialog.setOnKeyListener((ignored,key,event)->{
                    if(key==KeyEvent.KEYCODE_BUTTON_B||key==KeyEvent.KEYCODE_BACK){if(event.getAction()==KeyEvent.ACTION_UP)cancelPending();return true;}
                    if(key==KeyEvent.KEYCODE_BUTTON_A){
                        if(event.getAction()==KeyEvent.ACTION_UP&&dialog!=null){
                            android.view.View focused=dialog.getCurrentFocus();
                            if(focused==suppress||focused==dialog.getButton(AlertDialog.BUTTON_POSITIVE)||focused==dialog.getButton(AlertDialog.BUTTON_NEGATIVE))focused.performClick();
                        }
                        return true;
                    }
                    return false;
                });
                dialog.show();
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setFocusableInTouchMode(true);
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).requestFocus();
            }catch(RuntimeException error){resolve(request,false,null,profile);runtime.recordFailure("client_compatibility_warning",error);}
        }
        private void resolve(CompletableFuture<Boolean> request,boolean accepted,android.widget.CheckBox suppress,String profile){
            if(pending!=request)return;
            accepted=accepted&&!request.isDone()&&clientReviewAllowed(profile);
            AlertDialog previous=dialog;dialog=null;pending=null;
            if(accepted&&suppress!=null&&suppress.isChecked())compatibilityWarningsEnabled(profile,false);
            request.complete(accepted);
            if(previous!=null)previous.dismiss();
        }
        void cancelPending(){if(pending!=null)resolve(pending,false,null,runtime.profiles.current());}
    }
    private final RestoreReview restoreReview=new RestoreReview();
    private SessionArchive.RestorePlan reviewRestore(File archive,boolean all)throws Exception {
        java.util.Properties manifest=SessionArchive.readManifest(archive);
        if(SessionArchive.allProfiles(manifest)!=all)throw new IOException(all?"Use Single Profile Restore for this archive.":"Use All Profile Restore for this archive.");
        SessionArchive.RestorePlan plan=new SessionArchive.RestorePlan(manifest,runtime.profiles);
        StringBuilder message=new StringBuilder();
        for(String id:plan.worlds) {
            message.append(plan.name(id)).append("\n").append(plan.describe(id)).append("\n\n");
        }
        if(plan.replaces())message.append("Replacing profile data restores the archived characters, settings and game files. More recent progress may be lost. Prior files are kept as recovery copies.\n\n");
        if(!all&&!plan.selected.equals(runtime.profiles.current()))message.append("The launcher will open ").append(plan.name(plan.selected)).append(".\n\n");
        if(all)message.append("The launcher will open ").append(plan.name(plan.selected)).append(" and restore the backed-up theme and controls. Omitted profiles keep their controls.\n\n");
        String version=manifest.getProperty("app_version","");
        if(version.matches("[a-zA-Z0-9. _+-]{1,48}"))message.append("TRASC ").append(version).append("  ·  ");
        String created=manifest.getProperty("created_utc","");
        if(created.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+Z"))message.append(created.substring(0,10)).append(" UTC  ·  ");
        message.append(android.text.format.Formatter.formatFileSize(this,plan.bytes)).append(" unpacked\n")
               .append(android.text.format.Formatter.formatFileSize(this,plan.bytes+SessionArchive.RESERVE)).append(" minimum staging space\n")
               .append(android.text.format.Formatter.formatFileSize(this,getFilesDir().getUsableSpace())).append(" available\n\n")
               .append("TRASC validates the archive before applying it, then checks each restored world again.");
        return restoreReview.confirm(runtime.profiles.current(),plan,message.toString())?plan:null;
    }
    private final class RestoreReview {
        private AlertDialog dialog;
        private CompletableFuture<Boolean> pending;
        boolean confirm(String profile,SessionArchive.RestorePlan plan,String message)throws Exception {
            CompletableFuture<Boolean> request=new CompletableFuture<>();
            runOnUiThread(()->show(profile,plan,message,request));
            try{return request.get();}
            catch(InterruptedException interrupted){request.complete(false);runOnUiThread(()->resolve(request,false,profile));Thread.currentThread().interrupt();return false;}
        }
        private void show(String profile,SessionArchive.RestorePlan plan,String message,CompletableFuture<Boolean> request){
            if(request.isDone()||pending!=null||!clientReviewAllowed(profile)){request.complete(false);return;}
            pending=request;
            try {
                android.widget.CheckBox consent=new android.widget.CheckBox(MainActivity.this);
                consent.setText("Replace the local data or runtimes listed above");
                consent.setChecked(false);
                if(launcherController!=null)launcherController.reset();
                AlertDialog.Builder builder=new AlertDialog.Builder(MainActivity.this)
                    .setTitle(plan.all?"All Profile Restore":"Single Profile Restore")
                    .setMessage(message)
                    .setPositiveButton("Confirm restore",(ignored,which)->resolve(request,!plan.replaces()||consent.isChecked(),profile))
                    .setNegativeButton(android.R.string.cancel,(ignored,which)->resolve(request,false,profile))
                    .setOnCancelListener(ignored->resolve(request,false,profile));
                if(plan.replaces())builder.setView(consent);
                dialog=builder.create();
                dialog.setOnDismissListener(ignored->resolve(request,false,profile));
                dialog.setOnKeyListener((ignored,key,event)->{
                    if(key==KeyEvent.KEYCODE_BUTTON_B||key==KeyEvent.KEYCODE_BACK){if(event.getAction()==KeyEvent.ACTION_UP)cancelPending();return true;}
                    if(key==KeyEvent.KEYCODE_BUTTON_A){
                        if(event.getAction()==KeyEvent.ACTION_UP&&dialog!=null){
                            android.view.View focused=dialog.getCurrentFocus();
                            if(focused==consent||focused==dialog.getButton(AlertDialog.BUTTON_POSITIVE)||focused==dialog.getButton(AlertDialog.BUTTON_NEGATIVE))
                                if(focused!=null&&focused.isEnabled())focused.performClick();
                        }
                        return true;
                    }
                    return false;
                });
                dialog.show();
                android.widget.Button apply=dialog.getButton(AlertDialog.BUTTON_POSITIVE);
                apply.setEnabled(!plan.replaces()||consent.isChecked());
                consent.setOnCheckedChangeListener((view,checked)->apply.setEnabled(checked));
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setFocusableInTouchMode(true);
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).requestFocus();
            }catch(RuntimeException error){resolve(request,false,profile);runtime.recordFailure("restore_review",error);}
        }
        private void resolve(CompletableFuture<Boolean> request,boolean accepted,String profile){
            if(pending!=request)return;
            accepted=accepted&&!request.isDone()&&clientReviewAllowed(profile);
            AlertDialog previous=dialog;dialog=null;pending=null;
            request.complete(accepted);
            if(previous!=null)previous.dismiss();
        }
        void cancelPending(){if(pending!=null)resolve(pending,false,runtime.profiles.current());}
    }
    private String restoredActivation(){return getSharedPreferences("session-restoration",MODE_PRIVATE).getString("activation","");}
    private ControllerManager createController(){controllerProfile=runtime.profiles.current();controllerActivation=restoredActivation();File selectedWork;
        try{selectedWork=new File(runtime.profiles.home(controllerProfile),"work");}catch(IOException e){throw new IllegalStateException(e);}
        return new ControllerManager(this,selectedWork,runtime.profiles.family(controllerProfile),event->runOnUiThread(()->{
        if(!isDestroyed()&&web!=null)web.evaluateJavascript("window.clientInputEvent && window.clientInputEvent("+event+")",null);
    }));}
    interface UiResult {Object run()throws Exception;}
    private void profileUi(String id,String profile,UiResult task){runOnUiThread(()->{
        try(WorldProfiles.Lease ignored=runtime.profiles.enter(profile)){if(!profile.equals(controllerProfile)||!restoredActivation().equals(controllerActivation)){controller.close();controller=createController();}reply(id,task.run(),null);}
        catch(Exception e){reply(id,null,e);}
    });}
    private boolean submit(Runnable task){try{tasks.execute(task);return true;}catch(RejectedExecutionException ignored){return false;}}
    private void service(){startForegroundService(new Intent(this,ServerService.class));}
    private void reply(String id,Object result,Exception error){
        try {
            JSONObject json=new JSONObject().put("ok",error==null);
            if(error==null)json.put("result",result);else json.put("error",error.getMessage()==null?error.toString():error.getMessage());
            final String script="window.nativeReply("+JSONObject.quote(id)+","+json+")";
            runOnUiThread(()->{if(!isDestroyed()&&web!=null)web.evaluateJavascript(script,null);});
        }catch(Exception ignored){}
    }
    final class Bridge {
        @JavascriptInterface public void launcherKeyboard(boolean show){runOnUiThread(()->{
            if(web==null||isDestroyed()||!hasWindowFocus())return;
            android.view.inputmethod.InputMethodManager keyboard=(android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE);
            if(show){web.requestFocus();keyboard.showSoftInput(web,android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);}
            else keyboard.hideSoftInputFromWindow(web.getWindowToken(),0);
        });}
        // A physical-input rebinding surface can temporarily own the controller.
        @JavascriptInterface public void launcherMenuSuspended(boolean suspended){launcherMenuSuspended=suspended;runOnUiThread(()->{if(launcherController!=null)launcherController.reset();});}
        @JavascriptInterface public void call(String id,String operation,String input){
            final String submittedProfile=runtime.profiles.current();
            submit(()->{
                WorldProfiles.Lease lease=null;
                try {
                    JSONObject args=new JSONObject(input);Object result;
                    if(!Arrays.asList("native_state","client_native_state","runtime_log","logs","session_cancel","lon_input_state","lon_input_cancel").contains(operation))runtime.requireRecovered();
                    final String profile=operation.equals("native_state")?runtime.profiles.current():args.optString("__profile",submittedProfile);
                    if(operation.equals("sd_progress")||operation.equals("sd_cancel")){
                        reply(id,sdStorage.progress(operation.equals("sd_cancel")),null);return;
                    }
                    if(operation.equals("initial_copy_state")||operation.equals("initial_copy_cancel")){
                        InitialSource selection=initialSource;
                        if(selection==null||!profile.equals(runtime.profiles.current()))throw new IOException("Select a client first");
                        reply(id,selection.progress(operation.equals("initial_copy_cancel")),null);return;
                    }
                    if(operation.equals("lon_input_state")||operation.equals("lon_input_cancel")) {
                        reply(id,operation.equals("lon_input_cancel")?SafLonImport.cancel():SafLonImport.state(),null);return;
                    }
                    if(SafLonImport.busy()) {
                        if(operation.equals("native_state")){reply(id,runtime.nativeState(),null);return;}
                        if(operation.equals("client_native_state")){reply(id,clientRuntime.state(),null);return;}
                        if(operation.equals("runtime_log")||operation.equals("logs")){reply(id,runtime.logs(operation.equals("runtime_log")?"runtime.log":args.optString("name","control.log")),null);return;}
                        throw new IOException("A Legends of Norrath input transfer is in progress. Finish or cancel it first.");
                    }
                    if(operation.equals("profile_switch")) {
                        final JSONObject changed=runtime.switchProfile(profile,args.getString("profile"));
                        runOnUiThread(()->{controller.close();controller=createController();reply(id,changed,null);});
                        return;
                    }
                    if(runtime.sessionBusy&&Arrays.asList("native_state","session_cancel").contains(operation)) {
                        reply(id,operation.equals("session_cancel")?runtime.cancelSession():runtime.nativeState(),null);return;
                    }
                    lease=runtime.profiles.enter(profile);
                    if(runtime.sessionBusy&&!operation.equals("native_state")&&!operation.equals("runtime_log")&&!operation.equals("logs")&&!operation.equals("client_native_state"))throw new IOException("A profile backup or restore is in progress");
                    switch(operation){
                        case "native_state": result=runtime.nativeState();break;
                        case "profile_create": {
                            String world=WorldTemplate.create(runtime.profiles,args);
                            result=WorldTemplate.worldRecord(runtime.profiles,world);
                            break;
                        }
                        case "profile_template_open":
                            runOnUiThread(()->pick(id,"template-open",profile,null,false));return;
                        case "profile_template_save": {
                            JSONObject template=WorldTemplate.validate(args.getJSONObject("template"));
                            runOnUiThread(()->pick(id,"template-save",profile,template,false));return;
                        }
                        case "native_files": result=runtime.browseFiles(args);break;
                        case "sd_internal": case "sd_release": case "sd_use_export":
                            service();
                            try{result=sdStorage.manage(runtime,clientRuntime,operation,null,args);}
                            finally{stopIdleService();}
                            break;
                        case "profile_clear_review": case "profile_clear":
                        case "world_storage_scan": case "world_storage_delete": case "world_storage_retention":
                            // Drain outstanding requests without holding lifecycle monitors.
                            // The exclusive profile lease keeps writers out during long walks.
                            runtime.profiles.beginSessionMaintenance();
                            try {
                                synchronized(clientRuntime) {synchronized(runtime) {
                                    if(runtime.alive()||runtime.installing||runtime.archiveBusy||runtime.sessionBusy||clientRuntime.alive()||clientRuntime.busy)
                                        throw new IOException("Stop the game and server runtime before managing storage");
                                    service();
                                }}
                                if(operation.startsWith("profile_clear")) {
                                    result=runtime.profileData(operation,args);
                                    if(operation.equals("profile_clear"))
                                        runOnUiThread(()->{if(!isDestroyed()){controller.close();controller=createController();}});
                                } else result=runtime.worldStorage(operation,args);
                            } finally {
                                runtime.profiles.endMaintenance();
                                if(!runtime.alive()&&!clientRuntime.alive())stopService(new Intent(MainActivity.this,ServerService.class));
                            }
                            break;
                        case "file_delete_preview": case "file_delete":
                            synchronized(clientRuntime) {synchronized(runtime) {
                                if(runtime.alive()||runtime.installing||runtime.archiveBusy||runtime.sessionBusy||clientRuntime.alive()||clientRuntime.busy)
                                    throw new IOException("Stop the client and server runtime before deleting files");
                                runtime.profiles.beginMaintenance();
                                try {service();result=runtime.cleanupFiles(operation,args);}
                                finally {runtime.profiles.endMaintenance();if(!runtime.alive()&&!clientRuntime.alive())stopService(new Intent(MainActivity.this,ServerService.class));}
                            }}
                            break;
                        case "client_native_state": result=clientRuntime.state();break;
                        case "client_dll_license":
                            profileUi(id,profile,()->{openMicrosoftLicense(args.getString("url"));return new JSONObject();});return;
                        case "client_directx_online": service();result=clientRuntime.installDirectX(null);break;
                        case "client_runtime_online": service();result=clientRuntime.installOnline();break;
                        case "client_second_screen": result=secondScreenSettings(profile,args);break;
                        case "client_compatibility_warnings":
                            if(args.has("enabled")) {
                                if(!(args.get("enabled") instanceof Boolean))throw new IOException("Compatibility warnings setting must be true or false");
                                compatibilityWarningsEnabled(profile,args.getBoolean("enabled"));
                            }
                            result=new JSONObject().put("profile",profile).put("enabled",compatibilityWarningsEnabled(profile));break;
                        case "client_start":
                            if(!reviewClientLaunch(profile,args)||!clientReviewAllowed(profile)){result=new JSONObject().put("cancelled",true).put("message","Client launch cancelled");break;}
                            service();runOnUiThread(()->controller.capture(false));result=clientRuntime.start(args);break;
                        case "client_stop": clientRuntime.stop();if(!runtime.alive()&&!runtime.installing&&!runtime.archiveBusy)stopService(new Intent(MainActivity.this,ServerService.class));result=clientRuntime.state();break;
                        case "client_view":
                            if(!clientRuntime.alive()||!clientRuntime.displaySocket().exists())throw new IOException("Launch Wine desktop or the game before opening its display");
                            runOnUiThread(()->startActivity(new Intent(MainActivity.this,ClientActivity.class)));result=new JSONObject();break;
                        case "runtime_archive_download":
                            service();
                            try {runtime.downloadRuntimeArchive();result=runtime.nativeState();}
                            finally {if(!runtime.alive()&&!clientRuntime.alive()&&!runtime.installing&&!runtime.archiveBusy&&!clientRuntime.busy)stopService(new Intent(MainActivity.this,ServerService.class));}
                            break;
                        case "runtime_install": service();runtime.installOnline();result=runtime.nativeState();break;
                        case "runtime_start": service();runtime.start();result=runtime.nativeState();break;
                        case "runtime_stop": runtime.stop();if(!clientRuntime.alive()&&!clientRuntime.busy&&!runtime.archiveBusy)stopService(new Intent(MainActivity.this,ServerService.class));result=runtime.nativeState();break;
                        case "runtime_log": result=runtime.logs("runtime.log");break;
                        case "log_retention": result=runtime.logRetention(args);break;
                        case "clear_logs":
                            synchronized(clientRuntime){result=runtime.clearLogs(args,clientRuntime.alive()||clientRuntime.busy);}
                            break;
                        case "logs": result=runtime.logs(args.optString("name","control.log"));break;
                        case "export_logs": service();result=runtime.exportLogs();break;
                        case "session_cancel":result=runtime.cancelSession();break;
                        case "session_backup_all":service();runOnUiThread(()->controller.capture(false));result=runtime.backupAllSessions(args.optJSONObject("launcher_preferences"),null);break;
                        case "session_backup": service();runOnUiThread(()->controller.capture(false));result=runtime.backupSession();break;
                        case "controller_state": profileUi(id,profile,()->controller.state());return;
                        case "controller_save": profileUi(id,profile,()->{controller.configure(args,true);return controller.state();});return;
                        case "controller_capture": profileUi(id,profile,()->{controller.capture(args.optBoolean("active")&&hasWindowFocus());return controller.state();});return;
                        case "pick": runOnUiThread(()->pick(id,args.optString("kind","file"),profile,args.optJSONObject("launcher_preferences"),args.optBoolean("guided",false)));return;
                        case "export": runOnUiThread(()->export(id,args.optString("path"),profile));return;
                        case "era_apply": case "era_restore":
                            synchronized(clientRuntime) {
                                if(!"traditional".equals(runtime.profiles.family(profile)))throw new IOException("Era rules belong to Traditional EQEmu");
                                if(clientRuntime.alive()||clientRuntime.busy)throw new IOException("Stop the client before switching era rules");
                                JSONObject response=runtime.request(operation,args);
                                if(!response.getBoolean("ok"))throw new IOException(response.optString("error"));
                                result=response.get("result");
                            }
                            break;
                        case "bots_generate": case "bots_socials_install": case "bots_socials_restore": case "bots_storage_enable":
                            synchronized(clientRuntime) {
                                if(clientRuntime.alive()||clientRuntime.busy)throw new IOException("Stop the client before changing bots, social buttons or bot storage");
                                JSONObject response=runtime.request(operation,args);
                                if(!response.getBoolean("ok"))throw new IOException(response.optString("error"));
                                result=response.get("result");
                            }
                            break;
                        case "initial_copy": {
                            InitialSource selected=initialSource;
                            if(selected==null)throw new IOException("Reselect the client ZIP or folder");
                            service();
                            result=selected.stage(runtime,clientRuntime,getContentResolver(),args);
                            initialSource=null;
                            break;
                        }
                        case "initial_world": case "world_update": case "world_restore":
                        case "setup_scan": case "setup_plan": case "setup_run":
                        case "client_settings_save":
                        case "client_host_save": case "client_host_restore": case "client_4gb_apply": case "client_4gb_restore": case "client_4gb_download": case "client_spellbook_apply": case "client_spellbook_restore":
                        case "import_client_zip": case "import_client_ui": case "activate_client_ui": case "restore_client_ui": case "prepare_client": case "export_client":
                        case "apply_spell_test": case "restore_spell_test":
                        case "client_addons_copy": case "client_dll_deploy":
                        case "set_takp_skeletons":
                        case "source_update_preview": case "source_update_apply":
                        case "build_update": case "deploy_update": case "offline_verify_build":
                        case "template_input_import": case "template_input_download": case "template_input_apply":
                        case "offline_source_prepare": case "offline_source_dependency": case "offline_source_export":
                        case "client_dll_sdk": case "client_dll_download":
                        case "opcode_apply": case "opcode_restore":
                        case "quest_sync_apply": case "lon_data_apply": case "custom_deployment_recover":
                            // Serialize submission with native launch; start also checks queued/running jobs.
                            synchronized(clientRuntime) {
                                if(clientRuntime.alive()||clientRuntime.busy)throw new IOException("Stop the embedded client before changing its files");
                                if(Arrays.asList("world_update","world_restore","initial_world").contains(operation))
                                    SdStorage.preflight(runtime,operation,args);
                                clientRuntime.prepareFileChanges();
                                JSONObject response=runtime.request(operation,args);
                                if(!response.getBoolean("ok"))throw new IOException(response.optString("error"));
                                result=response.get("result");
                            }
                            break;
                        default:
                            JSONObject response=runtime.request(operation,args);
                            if(!response.getBoolean("ok"))throw new IOException(response.optString("error"));
                            result=response.get("result");
                    }
                    reply(id,result,null);
                }catch(Exception e){
                    if(lease!=null&&operation.startsWith("runtime_"))runtime.status=e.getMessage();
                    if(lease!=null&&(operation.startsWith("runtime_")||operation.startsWith("client_")||operation.equals("export_logs")))runtime.recordFailure(operation,e);
                    reply(id,null,e);
                }finally{if(lease!=null)lease.close();}
            });
        }
    }
    private void openMicrosoftLicense(String url)throws Exception {
        java.net.URI parsed=new java.net.URI(url);
        String host=parsed.getHost();
        if(host!=null)host=host.toLowerCase(java.util.Locale.ROOT);
        if(!"https".equalsIgnoreCase(parsed.getScheme())||parsed.getUserInfo()!=null
                ||(parsed.getPort()!=-1&&parsed.getPort()!=443)||host==null
                ||!(host.equals("microsoft.com")||host.endsWith(".microsoft.com")
                    ||host.equals("visualstudio.com")||host.endsWith(".visualstudio.com")||host.equals("aka.ms")))
            throw new IOException("Expected an HTTPS Microsoft license link");
        startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));
    }
    private void stopIdleService(){
        if(!runtime.alive()&&!clientRuntime.alive()&&!runtime.installing&&!runtime.archiveBusy&&!clientRuntime.busy)
            stopService(new Intent(MainActivity.this,ServerService.class));
    }
    private void pick(String id,String kind,String profile,JSONObject launcher,boolean guided){
        if(pickerId!=null){reply(id,null,new IOException("Finish the open file picker first"));return;}
        if(SafLonImport.busy()){reply(id,null,new IOException("Finish or cancel the Legends of Norrath input transfer first"));return;}
        boolean lonFolder=kind.equals("lon-data-folder"),lonZip=kind.equals("lon-data-zip");
        if((lonFolder||lonZip)&&!"custom".equals(runtime.profiles.family(profile))){reply(id,null,new IOException("Legends of Norrath data belongs to the Triptych Custom profile"));return;}
        try{pickerLease=runtime.profiles.enter(profile);}catch(Exception e){reply(id,null,e);return;}
        pickerId=id;pickerKind=kind;pickerLauncher=launcher;
        pickerGuided=guided&&("client".equals(kind)||"database".equals(kind));
        boolean allExport=kind.equals("session-export-all"),singleExport=kind.equals("session-export"),templateSave=kind.equals("template-save"),runtimeExport=kind.equals("runtime-export");
        boolean create=allExport||singleExport||templateSave||runtimeExport;
        if(SdStorage.picker(kind)&&!SdStorage.enabled()){
            try{startActivityForResult(SdStorage.permission(this),SD_ACCESS);}
            catch(Exception e){pickerLease.close();pickerLease=null;pickerId=null;reply(id,null,e);}
            return;
        }
        Intent intent=(lonFolder||kind.equals("initial-folder")||SdStorage.picker(kind))?new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE):new Intent(create?Intent.ACTION_CREATE_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(allExport||singleExport?"application/zip":templateSave?"application/json":runtimeExport?"application/gzip":"*/*");
        if(templateSave)intent.putExtra(Intent.EXTRA_TITLE,"trasc-world.json");
        if(lonFolder||lonZip||kind.startsWith("initial-"))intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        String stamp=new java.text.SimpleDateFormat("yyyyMMdd-HHmmss",java.util.Locale.ROOT).format(new java.util.Date());
        if(allExport)intent.putExtra(Intent.EXTRA_TITLE,"TRASC-All-Profiles-"+stamp+".zip");
        if(singleExport)intent.putExtra(Intent.EXTRA_TITLE,"TRASC-Profile-"+singleBackupName(profile)+"-"+stamp+".zip");
        try{
            if(runtimeExport)intent.putExtra(Intent.EXTRA_TITLE,runtime.runtimeArchiveFilename());
            startActivityForResult(intent,create?EXPORT:IMPORT);
        }catch(Exception e){pickerId=null;if(pickerLease!=null){pickerLease.close();pickerLease=null;}reply(id,null,e);}
    }
    /** Suggested document name only; the picker lets the user rename it. */
    private String singleBackupName(String profile) {
        String name;
        try{name=runtime.profiles.displayName(profile);}catch(Exception e){name=profile;}
        name=name==null?"":name.replaceAll("[^A-Za-z0-9._-]+","-").replaceAll("^[-.]+|[-.]+$","");
        if(name.length()>48)name=name.substring(0,48);
        return name.isEmpty()?"World":name;
    }
    private File exportFile(String path)throws IOException {
        File file=TarExtractor.path(runtime.work,path);
        if(!file.isFile() || file.toPath().startsWith(new File(runtime.work,"database").toPath()) || file.toPath().startsWith(new File(runtime.work,"run").toPath()))
            throw new IOException("Export a regular file; use Database backup for database data");
        return file;
    }
    private void export(String id,String path,String profile){
        if(pickerId!=null){reply(id,null,new IOException("Finish the open file picker first"));return;}
        try {
            pickerLease=runtime.profiles.enter(profile);
            File file=exportFile(path);pickerId=id;pickerKind=null;pickerLauncher=null;pickerGuided=false;exportPath=path;
            Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE,file.getName());
            startActivityForResult(intent,EXPORT);
        }catch(Exception e){pickerId=null;if(pickerLease!=null){pickerLease.close();pickerLease=null;}reply(id,null,e);}
    }
    private static final class JSONObjectSafeCancelled {final JSONObject value=new JSONObject();JSONObjectSafeCancelled(){try{value.put("cancelled",true).put("message","File selection cancelled");}catch(Exception ignored){}}}
    private String documentName(Uri uri,String fallback) {
        try(Cursor cursor=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(cursor!=null && cursor.moveToFirst() && !cursor.isNull(0)){
                String name=cursor.getString(0);
                if(name!=null && !name.isEmpty()) return name;
            }
        }
        return fallback;
    }
    @Override protected void onActivityResult(int request,int code,Intent data){
        super.onActivityResult(request,code,data);
        if(request==SD_ACCESS){
            if(pickerId==null)return;
            try{
                if(!SdStorage.enabled())throw new IOException("All files access was declined. You can still import a private copy.");
                startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION),IMPORT);
            }catch(Exception e){if(pickerLease!=null)pickerLease.close();pickerLease=null;reply(pickerId,null,e);pickerId=null;}
            return;
        }
        if(request!=IMPORT&&request!=EXPORT)return;
        String id=pickerId,kind=pickerKind,path=exportPath;JSONObject launcher=pickerLauncher;pickerId=null;pickerKind=null;pickerLauncher=null;
        boolean guided=pickerGuided;pickerGuided=false;
        WorldProfiles.Lease transferLease=pickerLease;pickerLease=null;
        if(id==null){if(transferLease!=null)transferLease.close();return;}
        if(code!=RESULT_OK||data==null||data.getData()==null){if(transferLease!=null)transferLease.close();reply(id,new JSONObjectSafeCancelled().value,null);return;}
        if(transferLease==null){reply(id,null,new IOException("Reopen the file picker in the selected profile"));return;}
        Uri uri=data.getData();
        if(SdStorage.picker(kind)){
            boolean accepted=submit(()->{
                try{
                    service();
                    java.nio.file.Path folder=SdStorage.folder(this,uri);
                    if("initial-link".equals(kind)){
                        InitialSource source=new InitialSource(uri,runtime.profiles.current(),true);
                        JSONObject picked=source.link(folder);initialSource=source;reply(id,picked,null);
                    }else reply(id,sdStorage.manage(runtime,clientRuntime,kind,folder,new JSONObject()),null);
                }catch(Exception failure){reply(id,null,failure);}
                finally{transferLease.close();stopIdleService();}
            });
            if(!accepted){transferLease.close();reply(id,null,new IOException("Busy. Reopen the picker."));}
            return;
        }
        if("initial-zip".equals(kind)||"initial-folder".equals(kind)){
            boolean accepted=submit(()->{
                try {
                    boolean folder="initial-folder".equals(kind);
                    InitialSource source=new InitialSource(uri,runtime.profiles.current(),folder);
                    JSONObject picked=source.select(getContentResolver(),documentName(uri,folder?"Game folder":"Client ZIP"));
                    initialSource=source;
                    reply(id,picked,null);
                }catch(Exception failure){reply(id,null,failure);}
                finally{transferLease.close();}
            });
            if(!accepted){transferLease.close();reply(id,null,new IOException("Busy. Reopen the picker."));}
            return;
        }
        if("template-open".equals(kind)||"template-save".equals(kind)||"template-fingerprint".equals(kind)){
            boolean accepted=submit(()->{
                try {
                    if("template-save".equals(kind)){
                        try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")){WorldTemplate.write(out,launcher);}
                        reply(id,new JSONObject().put("saved",true),null);
                    } else if("template-fingerprint".equals(kind)) {
                        String filename=documentName(uri,"");
                        try(InputStream in=getContentResolver().openInputStream(uri)){
                            reply(id,new JSONObject().put("filename",filename).put("sha256",WorldTemplate.fingerprint(in)),null);
                        }
                    } else {
                        try(InputStream in=getContentResolver().openInputStream(uri)){
                            reply(id,new JSONObject().put("template",WorldTemplate.read(in)),null);
                        }
                    }
                } catch(Exception e){reply(id,null,e);}
                finally{transferLease.close();}
            });
            if(!accepted){transferLease.close();reply(id,null,new IOException("Reopen the world template in the launcher"));}
            return;
        }
        service();
        if("lon-data-folder".equals(kind)||"lon-data-zip".equals(kind)) {
            try{SafLonImport.begin(runtime.profiles.current(),runtime.profiles.activeFamily());}
            catch(Exception e){transferLease.close();reply(id,null,e);return;}
            boolean accepted=submit(()->{
                try{reply(id,SafLonImport.stage(runtime,clientRuntime,getContentResolver(),uri,"lon-data-folder".equals(kind)),null);}
                catch(Exception e){runtime.recordFailure("lon_input_stage",e);if(e instanceof InterruptedIOException)reply(id,new JSONObjectSafeCancelled().value,null);else reply(id,null,e);}
                finally{transferLease.close();if(!runtime.alive()&&!clientRuntime.alive()&&!runtime.installing&&!runtime.archiveBusy&&!clientRuntime.busy)stopService(new Intent(MainActivity.this,ServerService.class));}
            });
            if(!accepted){SafLonImport.finish();transferLease.close();reply(id,null,new IOException("Launcher closed before the input transfer could start"));}
            return;
        }
        boolean accepted=submit(()->{
            File temp=null;android.os.ParcelFileDescriptor sessionDescriptor=null;boolean sessionTransport=false,destinationFinished=false;
            boolean allExport="session-export-all".equals(kind),singleExport="session-export".equals(kind),allImport="session-all".equals(kind),runtimeExport="runtime-export".equals(kind);
            boolean sessionImport=allImport||"session".equals(kind);
            try {
                if(allExport||singleExport||sessionImport){runtime.beginSessionTransport(sessionImport?"copy":"preparing");sessionTransport=true;}
                if(allExport||singleExport) {
                    // Both backups stream straight into the chosen document; a failure or Cancel deletes it below.
                    JSONObject result;
                    try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")) {
                        if(out==null)throw new IOException("Cannot write the selected backup destination");
                        result=allExport?runtime.backupAllSessions(launcher,out):runtime.backupSession(out);
                    }
                    destinationFinished=true;reply(id,result,null);return;
                }
                if(runtimeExport){
                    runtime.saveRuntimeArchive(uri);destinationFinished=true;
                    reply(id,new JSONObject().put("saved",true).put("message","Runtime archive saved"),null);
                    return;
                }
                if("runtime".equals(kind)){
                    try(InputStream in=getContentResolver().openInputStream(uri)){
                        if(in==null)throw new IOException("Cannot open selected runtime archive");
                        runtime.installOffline(in);
                    }
                    reply(id,runtime.nativeState(),null);
                    return;
                }
                if(request==EXPORT){
                    try(InputStream in=new FileInputStream(exportFile(path));OutputStream out=getContentResolver().openOutputStream(uri,"wt")){
                        if(out==null)throw new IOException("Cannot write the selected destination");SessionTransfer.copy(in,out,exportFile(path).length(),null,text->runtime.status=text);
                    }
                    reply(id,new JSONObject().put("message","File exported"),null);return;
                }
                String name=documentName(uri,"import.zip");
                name=name.replaceAll("[^a-zA-Z0-9._-]","_");if(name.length()>160)name=name.substring(name.length()-160);
                String unique=System.currentTimeMillis()+"-"+name;
                if ("template-input".equals(kind)) {
                    // The verified-input job owns and releases this private staging copy, including on mismatch.
                    temp=File.createTempFile(".trasc-template-", ".part", new File(runtime.work,"incoming"));
                    unique=temp.getName();
                } else {
                    temp=sessionImport?new File(getCacheDir(),runtime.profiles.current()+"/"+unique):new File(runtime.work,"incoming/"+unique);
                }
                runtime.status="Copying "+name+"…";
                if(sessionImport) {
                    // Seekable document providers can be verified directly. This avoids an extra
                    // full private copy of large ZIPs on SD/USB storage. Pipe providers fall back
                    // to the same fixed-buffer copy with explicit space checks.
                    File archiveSource=null;
                    try{sessionDescriptor=getContentResolver().openFileDescriptor(uri,"r");}catch(IOException unreadableDescriptor){sessionDescriptor=null;}
                    if(sessionDescriptor!=null&&sessionDescriptor.getStatSize()>=0) {
                        if(sessionDescriptor.getStatSize()>SessionArchive.MAX_ARCHIVE_BYTES)throw new IOException("Archive exceeds supported size");
                        File candidate=new File("/proc/self/fd/"+sessionDescriptor.getFd());
                        // Probe seekability independently from ZIP validation: a deliberately
                        // rejected seekable archive must never trigger a second large copy.
                        try(RandomAccessFile probe=new RandomAccessFile(candidate,"r")){probe.seek(1);archiveSource=candidate;}
                        catch(IOException nonseekable){sessionDescriptor.close();sessionDescriptor=null;}
                    }
                    if(archiveSource==null) {
                        if(sessionDescriptor!=null){sessionDescriptor.close();sessionDescriptor=null;}
                        long expected=-1;
                        try(Cursor cursor=getContentResolver().query(uri,new String[]{OpenableColumns.SIZE},null,null,null)){
                            if(cursor!=null&&cursor.moveToFirst()&&!cursor.isNull(0))expected=cursor.getLong(0);
                        }
                        temp.getParentFile().mkdirs();
                        try(InputStream in=getContentResolver().openInputStream(uri);FileOutputStream out=new FileOutputStream(temp)) {
                            if(in==null)throw new IOException("Cannot read backup file");
                            SessionTransfer.copy(in,out,expected,getCacheDir(),runtime.sessionProgress("copy"));
                            out.getFD().sync();
                        }
                        archiveSource=temp;
                    }
                    SessionArchive.RestorePlan approved=reviewRestore(archiveSource,allImport);
                    if(approved==null){reply(id,new JSONObjectSafeCancelled().value,null);return;}
                    JSONObject result=allImport?runtime.restoreAllSessions(archiveSource,approved)
                                               :runtime.restoreSession(archiveSource,approved);
                    runOnUiThread(()->{if(!isDestroyed()){controller.close();controller=createController();}});reply(id,result,null);return;
                }
                try(InputStream in=getContentResolver().openInputStream(uri)){if(in==null)throw new IOException("Cannot read file");RuntimeManager.copy(in,temp);}
                if("client-directx".equals(kind)){
                    try{reply(id,clientRuntime.installDirectX(temp),null);}finally{temp.delete();}
                }else if("client-runtime".equals(kind)){
                    try{reply(id,clientRuntime.installOffline(temp),null);}finally{temp.delete();}
                }else {
                    JSONObject result=new JSONObject().put("file",unique).put("path","incoming/"+unique).put("name",name).put("size",temp.length());
                    if(guided){
                        runtime.status="Checking "+name+"…";
                        long bytes=SetupInputPreview.inspect(temp,name,kind,runtime.profiles.activeFamily(),runtime.profiles.clientKind(runtime.profiles.current()));
                        if("client".equals(kind))result.put("client_bytes",bytes);
                    }
                    runtime.status="File imported: "+name;reply(id,result,null);
                }
            }catch(Exception e){
                if((allExport||singleExport||runtimeExport)&&!destinationFinished){
                    boolean removed=false;
                    try{removed=android.provider.DocumentsContract.deleteDocument(getContentResolver(),uri);}catch(Exception ignored){}
                    if(!removed)e=new IOException("Backup incomplete. The selected destination may contain a partial file. "+e.getMessage(),e);
                }
                if(temp!=null)temp.delete();runtime.status=e.getMessage();runtime.recordFailure(request==EXPORT?"save_export":"import_"+kind,e);if(e instanceof InterruptedIOException)reply(id,new JSONObjectSafeCancelled().value,null);else reply(id,null,e);}
            finally{
                if(sessionImport&&temp!=null)temp.delete();
                if(sessionDescriptor!=null)try{sessionDescriptor.close();}catch(IOException ignored){}

                if(sessionTransport)runtime.endSessionTransport();transferLease.close();
                if(!runtime.alive()&&!clientRuntime.alive()&&!runtime.installing&&!runtime.archiveBusy&&!clientRuntime.busy)stopService(new Intent(MainActivity.this,ServerService.class));
            }
        });
        if(!accepted)transferLease.close();
    }
    @Override public boolean dispatchKeyEvent(KeyEvent event){
        if(controller!=null&&controller.active()){
            if(launcherController!=null)launcherController.reset();
            return controller.key(event)||LauncherController.gamepad(event)||super.dispatchKeyEvent(event);
        }
        if(launcherController!=null&&!launcherMenuSuspended&&hasWindowFocus()&&launcherController.key(event))return true;
        return super.dispatchKeyEvent(event);
    }
    @Override public boolean dispatchGenericMotionEvent(MotionEvent event){
        if(controller!=null&&controller.active()){
            if(launcherController!=null)launcherController.reset();
            return controller.motion(event)||LauncherController.gamepad(event)||super.dispatchGenericMotionEvent(event);
        }
        if(launcherController!=null&&!launcherMenuSuspended&&hasWindowFocus()&&launcherController.motion(event))return true;
        return super.dispatchGenericMotionEvent(event);
    }
    @Override public void onWindowFocusChanged(boolean focus){super.onWindowFocusChanged(focus);if(!focus){if(controller!=null)controller.capture(false);if(launcherController!=null)launcherController.reset();}}
    @Override protected void onResume(){super.onResume();activityResumed=true;if(controller!=null)try(WorldProfiles.Lease ignored=runtime.profiles.enter(runtime.profiles.current())){if(!runtime.profiles.current().equals(controllerProfile)||!restoredActivation().equals(controllerActivation)){controller.close();controller=createController();}else controller.reload();}catch(IOException ignored){}if(web!=null)web.evaluateJavascript("if(typeof controllerLoaded!=='undefined'){controllerLoaded=false;if(currentTab==='client')loadController(true).catch(e=>notice(e.message,true));}",null);}
    @Override protected void onPause(){activityResumed=false;restoreReview.cancelPending();compatibilityReview.cancelPending();if(managementChrome!=null)managementChrome.cancelPending();if(controller!=null)controller.capture(false);if(launcherController!=null)launcherController.reset();super.onPause();}
    @Override public void onBackPressed(){if(controller.active()){controller.capture(false);return;}if(web!=null)web.evaluateJavascript("window.appBack && window.appBack()",null);}
    @Override protected void onDestroy(){activityResumed=false;restoreReview.cancelPending();compatibilityReview.cancelPending();if(managementChrome!=null)managementChrome.cancelPending();pickerId=null;if(pickerLease!=null){pickerLease.close();pickerLease=null;}if(launcherInputManager!=null)launcherInputManager.unregisterInputDeviceListener(launcherDevices);if(launcherController!=null)launcherController.reset();if(controller!=null)controller.close();if(web!=null){web.removeJavascriptInterface("Trasc");web.destroy();web=null;}tasks.shutdown();super.onDestroy();}
}
