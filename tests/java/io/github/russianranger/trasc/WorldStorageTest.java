package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import static io.github.russianranger.trasc.StorageFilesTest.*;

/** Disposable files only. Run with --large and -Xmx48m to exceed the browser's old limits. */
public class WorldStorageTest {
    static final String ROOT=WorldStorage.ROOT+"/",A="a".repeat(32),B="b".repeat(32),C="c".repeat(32);
    static final String BUILD="builds/world-715176a913f8",DBASE="backups/database-20261222-142610-14fa.sql.gz";
    static String record(String id,boolean progress) {
        return "{\"format\":1,\"id\":\""+id+"\",\"profile\":\"custom\",\"created\":1797914525.488323,"
            +(progress?"\"preserve_progress\":true,":"")+"\"inventory\":{\"sha256\":\""+"a".repeat(64)+"\",\"entries\":12,\"bytes\":1234}}";
    }
    static void point(Path w,String id,boolean progress)throws IOException {
        write(w,ROOT+id+"/manifest.json",record(id,progress));
        write(w,ROOT+id+"/world/server/bin/world","server");
        write(w,ROOT+id+"/world/database/mysql/players","character");
        write(w,ROOT+id+"/world/client/current/eqgame.exe","client");
    }
    static void current(Path w,String id,boolean progress)throws IOException {
        String report="{\"checkpoint\":\""+id+"\",\"status\":\"verified\",\"active\":\"715176a9\"}";
        write(w,WorldStorage.PREVIOUS,record(id,progress));
        write(w,ROOT+"report.json",report);write(w,ROOT+"last-verified.json",report);
    }
    static WorldStorage.Item find(WorldStorage.Review r,String path) {
        return r.items.stream().filter(i->i.path.equals(path)).findFirst().orElseThrow();
    }
    static void test(Path w,int files)throws Exception {
        File work=w.toFile();
        write(w,"client/current/eqgame.exe","live client");
        write(w,"server/bin/world","live binary");
        write(w,"maps/base/data","live map");
        write(w,"database/mysql/data","live data");
        write(w,"settings.json","private");
        write(w,ROOT+"active.json","{}");write(w,DBASE,"save");
        write(w,"backups/unknown.sql","personal");
        write(w,"backups/players-20261222-142610-1234abcd.zip","players");
        write(w,BUILD+"/sources/current/trasc-source.json","{\"commit\":\"715176a913f8"+"1".repeat(28)+"\"}");
        write(w,BUILD+"/builds/current/object","compiler");
        write(w,"builds/current/object","active");
        write(w,"builds/world-000000000000/user","unidentified");
        write(w,ROOT+"not-a-point/data","unmanaged");
        point(w,A,false);point(w,B,false);current(w,B,false);
        Files.createSymbolicLink(w.resolve(ROOT+A+"/world/server/maps"),w.resolve("maps"));
        Files.createSymbolicLink(w.resolve(ROOT+C),w.resolve("client"));
        Files.createSymbolicLink(w.resolve(BUILD+"/map-link"),w.resolve("maps"));
        WorldStorage.Review first=WorldStorage.scan(work);
        check(first.items.size()==5,"only known root items");
        check(first.canDiscard&&!first.retain,"manual discard is available for verified updates only");
        check(find(first,ROOT+A).suggested&&!find(first,ROOT+B).suggested&&find(first,BUILD).suggested,"selection");
        check(!find(first,DBASE).suggested&&find(first,DBASE).bytes==4,"database backup kept");
        rejects(()->WorldStorage.delete(work,List.of(ROOT+A,"../server"),first.token,""),"traversal");
        rejects(()->WorldStorage.delete(work,List.of(ROOT+A,ROOT+C),first.token,""),"link target");
        rejects(()->WorldStorage.delete(work,List.of(ROOT+A,ROOT+B),first.token,ROOT+B),"combined discard");
        rejects(()->WorldStorage.delete(work,List.of(ROOT+B),first.token,""),"implicit discard");
        check(Files.isRegularFile(w.resolve(ROOT+A+"/manifest.json")),"all targets validated before deletion");
        write(w,ROOT+"pending.json","{}");
        rejects(()->WorldStorage.delete(work,List.of(ROOT+A),first.token,""),"recovery pending");
        rejects(()->StorageFiles.preview(work,List.of(DBASE)),"generic file cleanup while pending");
        Files.delete(w.resolve(ROOT+"pending.json"));
        current(w,A,false);
        rejects(()->WorldStorage.delete(work,List.of(ROOT+A),first.token,""),"restore point changed");
        write(w,WorldStorage.PREVIOUS,"{}");
        rejects(()->WorldStorage.scan(work),"damaged previous marker");
        current(w,B,false);
        WorldStorage.Review second=WorldStorage.scan(work);
        write(w,ROOT+A+"/world/database/mysql/players","changed character");
        rejects(()->WorldStorage.delete(work,List.of(BUILD,ROOT+A),second.token,""),"nested change");
        check(Files.exists(w.resolve(BUILD)),"stale batch touched the cache");
        WorldStorage.retention(work,true);
        check(WorldStorage.scan(work).retain,"retention preference");
        WorldStorage.retention(work,false);
        write(w,ROOT+".removing-"+C+"/part","partial");
        Path big=w.resolve(ROOT+A+"/world/client/current");
        for(int i=0;i<files;i++){
            Path dir=big.resolve(Integer.toString(i/1000));
            if(i%1000==0)Files.createDirectory(dir);
            Files.createFile(dir.resolve(Integer.toString(i)));
        }
        try(RandomAccessFile sparse=new RandomAccessFile(big.resolve("large").toFile(),"rw")){sparse.setLength(5L<<30);}
        WorldStorage.Review third=WorldStorage.scan(work);
        check(find(third,ROOT+A).files==6L+files&&find(third,ROOT+A).bytes>(5L<<30),"64-bit totals on large tree");
        long removed=WorldStorage.delete(work,List.of(ROOT+A,BUILD,ROOT+".removing-"+C),third.token,"");
        check(removed>(5L<<30)&&!Files.exists(w.resolve(ROOT+A))&&!Files.exists(w.resolve(BUILD)),"bulk delete");
        for(String keep:List.of("maps/base/data","database/mysql/data","client/current/eqgame.exe","server/bin/world","builds/current/object",
                DBASE,"settings.json",ROOT+B+"/world/server/bin/world",ROOT+"active.json",WorldStorage.PREVIOUS,ROOT+"not-a-point/data",
                "builds/world-000000000000/user","backups/unknown.sql"))
            check(Files.isRegularFile(w.resolve(keep)),"lost "+keep);
        point(w,B,true);current(w,B,true);
        WorldStorage.Review protectedNew=WorldStorage.scan(work);
        check(!protectedNew.canDiscard,"new progress retained");
        rejects(()->WorldStorage.delete(work,List.of(ROOT+B),protectedNew.token,ROOT+B),"discard newer progress");
        point(w,B,false);current(w,B,false);
        WorldStorage.Review fourth=WorldStorage.scan(work);
        WorldStorage.delete(work,List.of(ROOT+B),fourth.token,ROOT+B);
        check(!Files.exists(w.resolve(WorldStorage.PREVIOUS))&&!Files.exists(w.resolve(ROOT+B)),"no dangling pointer after explicit discard");
        check(Files.exists(w.resolve(ROOT+"active.json")),"deployment evidence kept");
        WorldStorage.delete(work,List.of(DBASE),WorldStorage.scan(work).token,"");
        check(!Files.exists(w.resolve(DBASE)),"individual database backup removed");
        System.out.println("PASS world storage, protected previous, pending/stale/links, explicit discard, "+files+" extra client files");
    }
    public static void main(String[] args)throws Exception {
        Path parent=Files.createTempDirectory("storage-test");
        try{test(Files.createDirectory(parent.resolve("work")),args.length>0?200001:0);}
        finally{remove(parent);}
    }
}
