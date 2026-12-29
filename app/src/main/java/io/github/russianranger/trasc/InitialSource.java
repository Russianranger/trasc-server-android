package io.github.russianranger.trasc;

import android.content.ContentResolver;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import org.json.JSONObject;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.ZipFile;

/** Only a picker callback can issue a handle. JS never names a source or destination path. */
final class InitialSource {
    private final Uri uri;
    private final String profile,token=UUID.randomUUID().toString();
    private final boolean folder;
    private Path linked;
    private String stamp;
    private volatile long copied,total;
    private volatile boolean cancelled;

    InitialSource(Uri uri,String profile,boolean folder) {
        this.uri=uri;this.profile=profile;this.folder=folder;
    }
    JSONObject link(Path card)throws Exception {
        linked=card;
        InitialClient plan=InitialClient.disk(profile,card,false);
        if(SdClient.bulk(plan)==0)throw new IOException("No compatible assets to link");
        stamp=plan.stamp();total=plan.bytes;
        return progress(false).put("token",token).put("name",card.getFileName().toString())
            .put("files",plan.count()).put("needed",SdClient.required(plan)).put("linked",true)
            .put("external",SdClient.bulk(plan)).put("folder",true);
    }
    JSONObject select(ContentResolver resolver,String label)throws Exception {
        InitialClient plan=open(resolver,null);
        stamp=plan.stamp();total=plan.bytes;
        return progress(false).put("token",token).put("name",label).put("files",plan.count())
            .put("needed",plan.required()).put("folder",folder);
    }
    JSONObject progress(boolean cancel)throws Exception {
        if(cancel)cancelled=true;
        return new JSONObject().put("profile",profile).put("bytes",total).put("copied",copied);
    }
    private InitialClient open(ContentResolver resolver,Path output)throws IOException {
        if(folder){
            SafLonImport.Provider docs=new SafLonImport.Provider(resolver,uri,true,false);
            InitialClient plan=InitialClient.folder(profile,docs,docs.root());
            if(output!=null){
                copy(plan,output,docs::open);
                if(cancelled||!stamp.equals(InitialClient.folder(profile,docs,docs.root()).stamp()))
                    throw new IOException("Game folder changed or the copy was cancelled. Choose the folder again.");
            }
            return plan;
        }
        try(ParcelFileDescriptor fd=resolver.openFileDescriptor(uri,"r")){
            if(fd==null||fd.getStatSize()<0)throw new IOException("Choose a local client ZIP on this device or SD card, or choose the game folder.");
            try(ZipFile zip=new ZipFile("/proc/self/fd/"+fd.getFd())){
                InitialClient plan=InitialClient.archive(profile,zip);
                if(output!=null)copy(plan,output,e->zip.getInputStream(zip.getEntry(e.id)));
                return plan;
            }
        }
    }
    private void copy(InitialClient plan,Path output,InitialClient.Reader reader)throws IOException {
        if(!plan.stamp().equals(stamp))throw new IOException("Client changed. Select it again.");
        if(output.getParent().toFile().getUsableSpace()<plan.required())
            throw new IOException("Insufficient internal space for this client, setup and a verified recovery point.");
        plan.copy(output,reader,!folder,bytes->{
            if(cancelled||Thread.currentThread().isInterrupted())throw new InterruptedIOException("Client copy cancelled");
            copied=bytes;
        });
    }
    JSONObject stage(RuntimeManager runtime,ClientRuntime client,ContentResolver resolver,JSONObject args)throws Exception {
        if(!profile.equals(args.optString("__profile"))||!token.equals(args.optString("token"))
                ||!profile.equals(runtime.profiles.current())||!Boolean.TRUE.equals(args.opt("confirmed")))
            throw new IOException("Select the client for this world again");
        runtime.profiles.beginSessionMaintenance();
        try {
            synchronized(client){synchronized(runtime){
                if(!runtime.alive()||runtime.sessionBusy||runtime.installing||runtime.archiveBusy||client.alive()||client.busy)
                    throw new IOException("Stop the game and open this world’s runtime first");
                JSONObject state=runtime.request("state",new JSONObject()).getJSONObject("result");
                if(!profile.equals(state.getString("profile"))||state.getBoolean("running")
                        ||!"empty".equals(state.getJSONObject("initial").getString("state")))
                    throw new IOException("Build Initial World needs an empty profile. Open Setup again.");
                org.json.JSONArray jobs=state.getJSONArray("jobs");
                for(int i=0;i<jobs.length();i++)
                    if(Arrays.asList("running","queued").contains(jobs.getJSONObject(i).getString("status")))
                        throw new IOException("Wait for the current operation to finish");
            }}
            Path root=runtime.work.toPath().resolve("incoming");
            if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)||Files.isSymbolicLink(runtime.work.toPath()))
                throw new IOException("Invalid client staging folder");
            Path live=root.resolve("initial-client"),tmp=root.resolve(".initial-client-part");
            if(Files.exists(live,LinkOption.NOFOLLOW_LINKS))throw new IOException("A client is already staged. Resume setup.");
            if(Files.exists(tmp,LinkOption.NOFOLLOW_LINKS)){
                if(!Files.isRegularFile(tmp.resolve(".owned"),LinkOption.NOFOLLOW_LINKS)||Files.isSymbolicLink(tmp))
                    throw new IOException("An unrecognized folder occupies the client staging area");
                SessionArchive.removeTree(tmp.toFile());
            }
            Files.createDirectory(tmp);
            try{
                Files.createFile(tmp.resolve(".owned"));
                copied=0;cancelled=false;
                InitialClient plan;
                int files;long bytes;
                if(linked==null){
                    plan=open(resolver,tmp.resolve("game"));files=plan.count();bytes=plan.bytes;
                }else{
                    plan=InitialClient.disk(profile,linked,false);
                    if(!SdStorage.enabled()||!stamp.equals(plan.stamp())||root.toFile().getUsableSpace()<SdClient.required(plan))
                        throw new IOException("Recheck the card, permission and internal free space before linking.");
                    SdClient sd=new SdClient(runtime.work.toPath(),profile,n->{
                        copied=n;if(cancelled)throw new InterruptedIOException("Link cancelled");
                    });
                    Path output=tmp.resolve("game");
                    sd.stage(plan,linked,output);
                    if(!stamp.equals(InitialClient.disk(profile,linked,false).stamp()))
                        throw new IOException("Source changed. Reselect your client.");
                    InitialClient staged=InitialClient.disk(profile,output,true);
                    files=staged.count()+1;bytes=staged.bytes+Files.size(output.resolve(SdClient.INDEX));
                }
                if(cancelled)throw new InterruptedIOException("Client copy cancelled");
                JSONObject receipt=new JSONObject().put("format",1).put("profile",profile).put("token",token)
                    .put("files",files).put("bytes",bytes).put("linked",linked!=null).put("stamp",stamp);
                Files.write(tmp.resolve("input.json"),receipt.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8),
                        StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE,StandardOpenOption.SYNC);
                AllProfileSwap.syncDirectory(tmp.toFile());
                Files.move(tmp,live,StandardCopyOption.ATOMIC_MOVE);
                AllProfileSwap.syncDirectory(root.toFile());
                return receipt;
            } finally { if(Files.exists(tmp,LinkOption.NOFOLLOW_LINKS))SessionArchive.removeTree(tmp.toFile()); }
        } finally {runtime.profiles.endMaintenance();}
    }
}
