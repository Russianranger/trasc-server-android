package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.util.*;


public final class SdClientHostTest {
    interface Trial { void run()throws Exception; }
    static void reject(Trial job)throws Exception {
        try{job.run();throw new AssertionError("Unexpected success");}
        catch(IOException expected){}
    }
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    static void write(Path root,String name,String data)throws Exception{
        Files.createDirectories(root.resolve(name).getParent());Files.writeString(root.resolve(name),data);
    }
    static void fixture(Path root,String family)throws Exception {
        for(String name:new String[]{"eqgame.exe","fu.s3d","sounds/a.wav","eqclient.ini","gequip5.s3d",
                "global6_chr.s3d","global_chr.s3d","spells_en.txt","UIFiles/Custom/atlas.dds","Logs/log 1.txt"})
            write(root,name,"original "+name);
        if(family.equals("custom"))write(root,"dinput8.dll","compiled DLL");
        if(family.equals("takp")){
            for(String n:new String[]{"eqmac.exe","eqmain.dll","eqgfx_dx8.dll","eqstr_en.txt"})write(root,n,"TAKP");
        }else write(root,"zone.eqg","modified zone");
    }
    static SdClient open(Path work,String family)throws Exception {
        SdClient sd=new SdClient(work,family,n->{});
        check(sd.read(sd.game));return sd;
    }
    static void exercise(Path dir,String family)throws Exception{
        Path work=dir.resolve("work"),game=work.resolve("client/current"),out=dir.resolve("SD card");
        Files.createDirectories(out);fixture(game,family);write(game,"trasc-client.json","private");
        SdClient first=new SdClient(work,family,n->{});
        SdClient aborted=new SdClient(work,family,n->{throw new InterruptedIOException("cancel");});
        reject(()->aborted.export(out));
        check(!Files.exists(game.resolve(SdClient.INDEX)));
        Path export=first.export(out);
        check(!Files.exists(export.resolve("trasc-client.json")));
        check(Files.readString(export.resolve("Logs/log 1.txt")).equals("original Logs/log 1.txt"));
        check(Files.readString(game.resolve("fu.s3d")).equals("original fu.s3d"));
        write(export,"fu.s3d","tampered fu.s3d");
        reject(()->new SdClient(work,family,n->{}).migrate(export));
        check(!Files.exists(game.resolve(SdClient.INDEX)));
        write(export,"fu.s3d","original fu.s3d");
        Files.createSymbolicLink(export.resolve("external"),out);
        reject(()->InitialClient.disk(family,export,false));
        Files.delete(export.resolve("external"));
        if(!family.equals("takp"))reject(()->InitialClient.disk("takp",export,false));
        reject(()->aborted.migrate(export));
        // Simulate process death after the original moved but before the
        // reference was published. Recovery must work with no SD access.
        SdClient crash=new SdClient(work,family,n->{
            Path asset=game.resolve("fu.s3d");
            if(Files.size(asset)==75){
                Files.delete(asset);
                throw new Error("power loss");
            }
        });
        try{crash.migrate(export);throw new AssertionError("no interruption");}
        catch(Error signal){if(!"power loss".equals(signal.getMessage()))throw signal;}
        Path away=dir.resolve("ejected");
        Files.move(export,away);
        SdClient.recover(work,family);
        check(Files.readString(game.resolve("fu.s3d")).equals("original fu.s3d"));
        check(!Files.exists(game.resolve(SdClient.INDEX)));
        Files.move(away,export);
        first.migrate(export);
        SdClient sd=open(work,family);
        check(sd.retainedExists());
        check(Files.readString(game.resolve("fu.s3d")).startsWith("TRASC-SD1 "));
        check(Files.readString(game.resolve("gequip5.s3d")).equals("original gequip5.s3d"));
        check(Files.readString(game.resolve("UIFiles/Custom/atlas.dds")).startsWith("original"));
        Path table=dir.resolve("map");
        check(sd.validate(game,false,table).count>=3);
        check(Files.readString(table).contains("fu.s3d")&&!Files.readString(table).contains(".ini"));
        reject(sd::release);
        Path moved=dir.resolve("another-card");Files.move(export,moved);
        reject(()->sd.validate(game,true,null));
        write(game,"eqclient.ini","played");
        sd.internal(); // no card
        check(Files.readString(game.resolve("fu.s3d")).equals("original fu.s3d"));
        check(Files.readString(game.resolve("eqclient.ini")).equals("played"));
        new SdClient(work,family,n->{}).migrate(moved);
        SdClient linked=open(work,family);
        linked.tested();
        write(moved,"fu.s3d","tampered fu.s3d");
        reject(linked::release);check(linked.retainedExists());
        reject(()->linked.relink(moved));
        write(moved,"fu.s3d","original fu.s3d");
        Files.move(moved,export);
        linked.relink(export);
        reject(linked::release);
        linked.tested();linked.release();
        check(!linked.retainedExists());
        write(game,"fu.s3d","local update");
        SdClient custom=open(work,family);
        custom.validate(game,true,table);
        check(!Files.readString(table).contains("fu.s3d"));
        check(Files.readString(export.resolve("fu.s3d")).equals("original fu.s3d"));
        Path after=custom.export(out);
        check(Files.readString(after.resolve("fu.s3d")).equals("local update"));
        check(Files.readString(after.resolve("eqclient.ini")).equals("played"));
        check(Files.readString(after.resolve("global_chr.s3d")).equals("original global_chr.s3d"));
        custom.internal();check(!Files.exists(game.resolve(SdClient.INDEX)));
        check(Files.readString(game.resolve("fu.s3d")).equals("local update"));
        Path setup=Files.createDirectory(dir.resolve("setup"));
        InitialClient selected=InitialClient.disk(family,export,false);
        SdClient fresh=new SdClient(setup,family,n->{});
        Path stage=setup.resolve("game");
        fresh.stage(selected,export,stage);fresh.validate(stage,true,null);
        check(Files.isRegularFile(stage.resolve(SdClient.INDEX)));
        check(Files.readString(stage.resolve("global_chr.s3d")).startsWith("TRASC-SD1 "));
        if(family.equals("custom"))check(Files.readString(stage.resolve("dinput8.dll")).equals("compiled DLL"));
        String index=Files.readString(stage.resolve(SdClient.INDEX));
        Files.writeString(stage.resolve(SdClient.INDEX),index.replace("fu.s3d","../fu.s3d"));
        reject(()->new SdClient(setup,family,n->{}).read(stage));
    }
    public static void main(String[] args)throws Exception{
        Path temp=Files.createTempDirectory("sd-fixture");
        try{
            for(String family:List.of("custom","traditional","takp"))exercise(temp.resolve(family),family);
            Path work=temp.resolve("large"),card=temp.resolve("volume");
            Files.createDirectories(work);fixture(card,"custom");
            try(RandomAccessFile f=new RandomAccessFile(card.resolve("large.eqg").toFile(),"rw")){f.setLength((1L<<32)+19);}
            InitialClient p=InitialClient.disk("custom",card,false);
            check(SdClient.bulk(p)>(1L<<32)&&SdClient.required(p)<p.required()-(7L<<30));
            check(Files.deleteIfExists(card.resolve("large.eqg")));
            try(RandomAccessFile f=new RandomAccessFile(card.resolve("large.eqg").toFile(),"rw")){f.setLength(96L<<20);}
            SdClient sd=new SdClient(work,"custom",n->{});
            sd.stage(InitialClient.disk("custom",card,false),card,work.resolve("game"));
            check(Files.size(work.resolve("game/large.eqg"))<100);
            System.out.println("PASS SD client export, migration, relink, verified reclaim, rollback, card removal, all families, 64-bit sizing and bounded streaming");
        }finally{
            try(var files=Files.walk(temp)){for(Path p:files.sorted(Comparator.reverseOrder()).toList())Files.delete(p);}
        }
    }
}
