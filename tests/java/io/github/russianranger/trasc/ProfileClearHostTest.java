package io.github.russianranger.trasc;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public final class ProfileClearHostTest {
    interface Op {void run()throws Exception;}
    static void rejected(Op op)throws Exception {
        try{op.run();throw new AssertionError("Unsafe action accepted");}catch(IOException expected){}
    }
    static void require(boolean value,String why){if(!value)throw new AssertionError(why);}
    static void write(Path file,String value)throws IOException {
        Files.createDirectories(file.getParent());Files.writeString(file,value);
    }
    static void select(WorldProfiles p,String id)throws Exception {
        p.beginSwitch(p.current());
        try{p.select(id);}finally{p.endSwitch();}
    }
    static void backupIsolation(File root,String id)throws Exception {
        Path work=root.toPath();
        String old=WorldStorageTest.A,recent=WorldStorageTest.B;
        for(String point:List.of(old,recent)){
            WorldStorageTest.point(work,point,false);
            write(work.resolve(WorldStorage.ROOT+"/"+point+"/manifest.json"),
                WorldStorageTest.record(point,false).replace("custom",id));
        }
        write(work.resolve(WorldStorage.PREVIOUS),WorldStorageTest.record(recent,false).replace("custom",id));
        WorldStorage.Review review=WorldStorage.scan(root,id);
        require(review.items.size()==2&&!review.canDiscard,"Both backups and protected current point");
        rejected(()->WorldStorage.scan(root,"custom"));
        String target=WorldStorage.ROOT+"/"+old;
        rejected(()->WorldStorage.delete(root,id,List.of(WorldStorage.ROOT+"/"+recent),review.token,""));
        WorldStorage.delete(root,id,List.of(target),review.token,"");
        require(Files.exists(work.resolve(WorldStorage.ROOT+"/"+recent+"/manifest.json"))&&!Files.exists(work.resolve(target)),"Scoped cleanup");
        WorldStorage.retention(root,id,true);
        require(WorldStorage.scan(root,id).retain,"Per-profile retention");
        write(work.resolve(WorldStorage.ROOT+"/pending.json"),"pending");
        rejected(()->WorldStorage.scan(root,id));
        Files.delete(work.resolve(WorldStorage.ROOT+"/pending.json"));
    }

    static void test(Path data)throws Exception {
        File base=Files.createDirectories(data.resolve("files")).toFile();
        File cache=Files.createDirectories(data.resolve("cache")).toFile();
        WorldProfiles p=new WorldProfiles(base);
        String named=p.create("Old friends","traditional","rof2","","");
        Map<String,Path> worlds=new HashMap<>();
        List<String> preferences=new ArrayList<>();
        Path shared=base.toPath().resolve("all-session-recovery/prior");
        write(shared,"untouched");
        for(String id:p.ids()){
            Path home=p.home(id).toPath();
            Path player=home.resolve("work/database/characters");
            worlds.put(id,player);write(player,id);write(home.resolve("work/client/current/eqgame.exe"),id);
            write(home.resolve("rootfs/etc/marker"),id);write(home.resolve("work/backups/local.zip"),id);
            write(home.resolve("work/builds/objects"),id);write(home.resolve("work/exports/profile.zip"),id);
            write(home.resolve("client-backend/client.py"),id);write(home.resolve("client-runtime-install/stage"),id);
            write(home.resolve("backend/engine.py"),id);write(cache.toPath().resolve(id+"-client/zip"),id);
            write(new ClientTransientPaths(base,id).tmp.toPath().resolve("wine"),id);
        }
        for(String id:List.of("traditional","takp"))backupIsolation(p.home(id).toPath().resolve("work").toFile(),id);
        rejected(()->new ProfileClear(p,cache,"../custom"));
        select(p,"traditional");
        ProfileClear c=new ProfileClear(p,cache,"traditional");
        Path home=p.home("traditional").toPath(),player=worlds.get("traditional");
        Files.createSymbolicLink(home.resolve("work/link"),worlds.get("custom").getParent());
        ProfileClear.Review old=c.review();
        rejected(()->c.clear(old,old.token,"",preferences::add,i->{}));
        rejected(()->c.clear(old,"other","CLEAR",preferences::add,i->{}));
        write(player,"newer progress");
        rejected(()->c.clear(old,old.token,"CLEAR",preferences::add,i->{}));
        Path pending=home.resolve("work/backups/world-update/pending.json");
        write(pending,"stop");rejected(c::review);Files.delete(pending);
        ProfileClear.Review review=c.review();
        select(p,"custom");
        rejected(()->c.clear(review,review.token,"CLEAR",preferences::add,i->{}));
        select(p,"traditional");
        // Simulate process loss at both sides of the durable boundary.
        try{c.clear(review,review.token,"CLEAR",preferences::add,i->{throw new Error("interrupted");});}
        catch(Error expected){require("interrupted".equals(expected.getMessage()),"wrong failure");}
        ProfileClear.recoverAll(p,cache,preferences::add);
        require(Files.readString(player).equals("newer progress")&&preferences.isEmpty(),"Undo uncommitted detach");
        ProfileClear.Review approved=c.review();
        rejected(()->c.clear(approved,approved.token,"CLEAR",id->{throw new IOException("interrupted");},i->{}));
        ProfileClear.recoverAll(p,cache,preferences::add);
        require(preferences.equals(List.of("traditional"))&&!Files.exists(home),"Recover committed clear");
        require(!Files.exists(cache.toPath().resolve("traditional-client"))&&!new ClientTransientPaths(base,"traditional").tmp.exists(),"Transient files removed");
        for(String id:List.of("custom","takp",named))require(id.equals(Files.readString(worlds.get(id))),"Unrelated world changed");
        write(player,"new setup");ProfileClear.recoverAll(p,cache,preferences::add);
        for(String id:List.of("custom","takp",named)){
            select(p,id);
            ProfileClear clear=new ProfileClear(p,cache,id);
            ProfileClear.Review info=clear.review();
            clear.clear(info,info.token,"CLEAR",preferences::add,i->{});
            require(!Files.exists(p.home(id).toPath().resolve("client-backend"))&&!Files.exists(p.home(id).toPath().resolve("client-runtime-install")),"Detached client runtime files");
            require(!Files.exists(worlds.get(id))&&Files.readString(player).equals("new setup"),"Clear is profile-local");
        }
        require(new WorldProfiles(base).displayName(named).equals("Old friends")&&Files.readString(shared).equals("untouched"),"Registry and common recovery kept");
    }

    public static void main(String[] args)throws Exception {
        Path tmp=Files.createTempDirectory("clear-profile-");
        try{test(tmp);System.out.println("PASS profile isolation, scoped backups, symlinks, stale confirmations and interrupted clear");}
        finally{SessionArchive.removeTree(tmp.toFile());}
    }
}
