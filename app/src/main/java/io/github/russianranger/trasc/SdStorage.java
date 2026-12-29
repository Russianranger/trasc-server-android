package io.github.russianranger.trasc;

import android.annotation.TargetApi;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.os.storage.*;
import android.provider.DocumentsContract;
import android.provider.Settings;
import org.json.JSONObject;
import java.io.*;
import java.nio.file.*;
import java.util.*;

/** The web UI receives opaque tokens and display names only. */
final class SdStorage {
    static boolean enabled(){return Build.VERSION.SDK_INT>=30&&Environment.isExternalStorageManager();}
    static boolean picker(String kind){return Arrays.asList("initial-link","sd-export","sd-link","sd-relink").contains(kind);}
    @TargetApi(30)
    static Intent permission(Context context)throws IOException {
        if(Build.VERSION.SDK_INT<30)throw new IOException("Folder linking requires Android 11 or newer. Use a private copy.");
        return new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,Uri.parse("package:"+context.getPackageName()));
    }
    @TargetApi(30)
    static Path folder(Context context,Uri uri)throws IOException {
        if(!enabled())throw new IOException("Allow All files access for TRASC to use a local game folder.");
        if(!"com.android.externalstorage.documents".equals(uri.getAuthority())||!DocumentsContract.isTreeUri(uri))
            throw new IOException("Use Android’s local storage or SD card picker, or import a private copy.");
        String[] parts=DocumentsContract.getTreeDocumentId(uri).split(":",2);
        if(parts.length!=2||parts[1].isEmpty()||parts[1].startsWith("/")||parts[1].contains("\\"))
            throw new IOException("Choose a game subfolder on the card.");
        for(StorageVolume v:context.getSystemService(StorageManager.class).getStorageVolumes()){
            if("primary".equals(parts[0])?!v.isPrimary():!parts[0].equalsIgnoreCase(v.getUuid()))continue;
            File directory=v.getDirectory();
            if(directory==null||!(Environment.MEDIA_MOUNTED.equals(v.getState())||Environment.MEDIA_MOUNTED_READ_ONLY.equals(v.getState())))continue;
            Path root=directory.toPath().toRealPath();
            Path result=SdClient.safe(root,parts[1]);
            if(!result.startsWith(root)||result.equals(root))throw new IOException("Invalid SD directory");
            SdClient.checkRoot(result);
            return result;
        }
        throw new IOException("Insert the card and select its game folder again.");
    }
    // Cache the small catalog identity for status polling. Launch and
    // maintenance always reload and validate the complete catalog.
    private static Path cachedIndex;
    private static String cachedId;
    private static java.nio.file.attribute.BasicFileAttributes cachedInfo;
    private static synchronized String indexId(Path index)throws IOException {
        java.nio.file.attribute.BasicFileAttributes now=SdClient.info(index);
        if(!index.equals(cachedIndex)||!now.lastModifiedTime().equals(cachedInfo.lastModifiedTime())
                ||!Objects.equals(now.fileKey(),cachedInfo.fileKey())||now.size()!=cachedInfo.size()){
            cachedId=SdClient.indexId(index);cachedIndex=index;cachedInfo=now;
        }
        return cachedId;
    }
    static JSONObject status(RuntimeManager runtime)throws Exception {
        String profile=runtime.profiles.current();
        Path work=runtime.work.toPath(),live=work.resolve("client/current");
        JSONObject s=new JSONObject().put("supported",Build.VERSION.SDK_INT>=30)
            .put("access",enabled()).put("installed",Files.isRegularFile(live.resolve("trasc-client.json"),LinkOption.NOFOLLOW_LINKS))
            .put("linked",Files.exists(live.resolve(SdClient.INDEX),LinkOption.NOFOLLOW_LINKS))
            .put("staged",Files.exists(work.resolve("incoming/initial-client/game/"+SdClient.INDEX),LinkOption.NOFOLLOW_LINKS));
        if(s.getBoolean("linked")||s.getBoolean("staged")){
            boolean available=false,retained=false;
            try{
                Path index=s.getBoolean("linked")?live:work.resolve("incoming/initial-client/game");
                String id=indexId(index.resolve(SdClient.INDEX));
                Path location=work.resolve(".sd-links/"+profile+"-"+id+".folder");
                retained=Files.isDirectory(work.resolve(".sd-retained/"+id),LinkOption.NOFOLLOW_LINKS);
                if(enabled()&&Files.isRegularFile(location,LinkOption.NOFOLLOW_LINKS)&&Files.size(location)<=4096)
                    available=Files.isDirectory(Paths.get(new String(Files.readAllBytes(location),java.nio.charset.StandardCharsets.UTF_8)),LinkOption.NOFOLLOW_LINKS);
            }catch(Exception ignored){}
            s.put("available",available).put("retained",retained);
        }
        return s;
    }
    static void preflight(RuntimeManager runtime,String operation,JSONObject args)throws Exception {
        Path work=runtime.work.toPath(),live=work.resolve("client/current");
        if("world_restore".equals(operation)){
            String id=args.optString("checkpoint");
            if(!id.matches("[0-9a-f]{32}"))throw new IOException("Review the selected recovery point again.");
            live=work.resolve("backups/world-update/"+id+"/world/client/current");
        }else if("initial_world".equals(operation)&&Files.isDirectory(work.resolve("incoming/initial-client/game")))
            live=work.resolve("incoming/initial-client/game");
        if(!Files.exists(live.resolve(SdClient.INDEX),LinkOption.NOFOLLOW_LINKS))return;
        if(!enabled())throw new IOException("Restore All files access and relink the client from World storage.");
        SdClient data=new SdClient(work,runtime.profiles.current(),n->{});
        if(data.read(live))data.validate(live,!"initial_world".equals(operation),null);
    }
    private volatile long done;
    private volatile boolean active,cancelled;
    private volatile String action="";
    private Path exported;
    private String token,owner;
    JSONObject progress(boolean cancel)throws Exception {
        if(cancel&&active)cancelled=true;
        return new JSONObject().put("active",active).put("done",done).put("action",action);
    }
    JSONObject manage(RuntimeManager runtime,ClientRuntime client,String op,Path choice,JSONObject args)throws Exception {
        String profile=runtime.profiles.current();
        runtime.profiles.beginSessionMaintenance();
        try{
            synchronized(client){synchronized(runtime){
                if(runtime.alive()||runtime.installing||runtime.archiveBusy||runtime.sessionBusy||client.alive()||client.busy)
                    throw new IOException("Exit the game and stop the server runtime first.");
            }}
            Path work=runtime.work.toPath();
            for(String pending:new String[]{"backups/world-update/pending.json","backups/world-update/pending.json.new",
                    "run/client-ui-import.json","backups/custom-deployment/journal.json","run/traditional-deploy.json",
                    "run/takp-assets-swap.json","run/takp-binaries-swap.json","run/source-update.json"})
                if(Files.exists(work.resolve(pending),LinkOption.NOFOLLOW_LINKS))
                    throw new IOException("Finish pending recovery before managing this client.");
            if(!enabled()&&!"sd_internal".equals(op))throw new IOException("Enable All files access for TRASC and retry.");
            action=op;done=0;cancelled=false;active=true;
            SdClient data=new SdClient(work,profile,n->{done=n;if(cancelled)throw new InterruptedIOException("Transfer cancelled");});
            JSONObject reply=new JSONObject().put("profile",profile);
            Path base=data.game;
            if(!Files.isRegularFile(base.resolve("trasc-client.json"),LinkOption.NOFOLLOW_LINKS)){
                if(!"sd-relink".equals(op))throw new IOException("Finish installing the client first.");
                base=work.resolve("incoming/initial-client/game");
            }
            boolean linked=data.read(base);
            if("sd-export".equals(op)){
                Path result=data.export(choice);
                exported=result;owner=profile;token=UUID.randomUUID().toString();
                return reply.put("token",token).put("name",result.getFileName().toString())
                    .put("message","Verified "+result.getFileName()+". Your active client has not changed.");
            }
            if("sd_use_export".equals(op)){
                if(token==null||!token.equals(args.getString("token"))||!profile.equals(owner)||!args.getBoolean("confirmed"))
                    throw new IOException("Choose the exported folder again.");
                choice=exported;token=null;op="sd-link";
            }
            if("sd-link".equals(op)&&!linked){
                data.migrate(choice);
                return reply.put("message","Linked "+choice.getFileName()+". Play and zone once before reclaiming internal copies.");
            }
            if(!linked)throw new IOException("No linked client. Refresh this world.");
            if("sd-relink".equals(op)){
                data.relink(choice);return reply.put("message","Verified the matching assets and relinked the game folder.");
            }
            if(!args.optBoolean("confirmed"))throw new IOException("Confirm the storage change first.");
            if("sd_internal".equals(op)){
                data.internal();return reply.put("message","The client is internal again. The SD folder is unchanged.");
            }
            if("sd_release".equals(op)&&data.retainedExists()){
                data.release();return reply.put("message","Verified the SD assets and reclaimed their private copies.");
            }
            throw new IOException("No retained copies for this world.");
        }finally{active=false;runtime.profiles.endMaintenance();}
    }
}
