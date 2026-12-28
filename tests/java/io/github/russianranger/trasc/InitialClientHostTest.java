package io.github.russianranger.trasc;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import static io.github.russianranger.trasc.LonInputTransfer.*;

public final class InitialClientHostTest {
    interface Trial {void run()throws Exception;}
    static void reject(Trial job)throws Exception {
        try{job.run();throw new AssertionError("Unexpected success");}
        catch(IOException expected){}
    }
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    static ZipFile zip(Path dir,String... paths)throws Exception {
        Path archive=Files.createTempFile(dir,"original",".zip");
        try(ZipOutputStream z=new ZipOutputStream(Files.newOutputStream(archive))){
            for(String path:paths){
                z.putNextEntry(new ZipEntry(path));
                z.write(new byte[]{5,6,7});z.closeEntry();
            }
        }
        return new ZipFile(archive.toFile());
    }
    static Entry f(String name,long n){return new Entry("external:"+name,name,false,n,1);}
    static final Entry root=new Entry("sd:Games/EQ","EQ",true,0,0);
    static class Provider implements Documents {
        List<Entry> list;
        Provider(Entry... values){list=Arrays.asList(values);}
        public List<Entry> children(Entry dir){return list;}
        public InputStream open(Entry f){return new ByteArrayInputStream(new byte[]{1,2,3});}
    }
    public static void main(String[] args)throws Exception{
        Path dir=Files.createTempDirectory("client-test");
        try{
            try(ZipFile z=zip(dir,"EQ/eqgame.exe","EQ/maps/a.dat","EQ/poknowledge.eqg","elsewhere.txt")){
                InitialClient c=InitialClient.archive("custom",z);
                check(c.count()==3&&c.bytes==9&&c.required()==14*InitialClient.GIB+18);
                Path out=dir.resolve("game");
                c.copy(out,e->z.getInputStream(z.getEntry(e.id)),true,n->{});
                check(Files.size(out.resolve("maps/a.dat"))==3&&!Files.exists(out.resolve("elsewhere.txt")));
                reject(()->c.copy(out,e->null,true,n->{}));
                reject(()->c.copy(dir.resolve("crc"),e->new ByteArrayInputStream(new byte[3]),true,n->{}));
                reject(()->InitialClient.archive("takp",z));
                check(c.stamp().equals(InitialClient.archive("custom",z).stamp()));
            }
            try(ZipFile z=zip(dir,"eqgame.exe","EQMac.exe","eqmain.dll","eqgfx_dx8.dll","eqstr_en.txt","spells_us.txt","global_chr.s3d")){
                check(InitialClient.archive("takp",z).count()==7);
                reject(()->InitialClient.archive("traditional",z));
            }
            for(String bad:new String[]{"../save","other/eqgame.exe","EQGAME.exe","/absolute","files\\data","trasc-client.json","x:mode","a//b","eqgame.exe/data"}){
                try(ZipFile z=zip(dir,"eqgame.exe","global_chr.s3d",bad)){reject(()->InitialClient.archive("custom",z));}
            }
            Entry game=f("EqGame.exe",3);
            Provider docs=new Provider(game,f("zone.s3d",3));
            InitialClient a=InitialClient.folder("traditional",docs,root);
            Path dest=dir.resolve("staged");
            a.copy(dest,docs::open,false,n->{});
            check(Files.size(dest.resolve(game.name))==3);
            reject(()->a.copy(dir.resolve("cancel"),docs::open,false,n->{throw new InterruptedIOException();}));
            reject(()->a.copy(dir.resolve("short"),e->new ByteArrayInputStream(new byte[2]),false,n->{}));
            reject(()->a.copy(dir.resolve("long"),e->new ByteArrayInputStream(new byte[4]),false,n->{}));
            Provider large=new Provider(game,f("huge.s3d",6*InitialClient.GIB));
            InitialClient b=InitialClient.folder("traditional",large,root);
            check(b.required()==22*InitialClient.GIB+6&&!b.stamp().equals(a.stamp()));
            for(Provider bad:new Provider[]{new Provider(),new Provider(game),new Provider(game,root),new Provider(game,f("aux",-1)),
                 new Provider(game,f("../save",3)),new Provider(game,f("Eqgame.EXE",4)),
                 new Provider(game,f("big",MAX_BYTES))})reject(()->InitialClient.folder("traditional",bad,root));
            System.out.println("Initial client ZIP, folder, size, cancellation and damaged input checks passed");
        }finally{SessionArchive.removeTree(dir.toFile());}
    }
}
