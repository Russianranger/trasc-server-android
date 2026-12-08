package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.util.Arrays;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Synthetic atlases and no game assets. Run with a small heap to catch archive buffering. */
public final class CompanionArtImportHostTest {
    private static byte[] sheet(int color){
        byte[] b=new byte[18+256*256*4];
        b[2]=2;b[13]=1;b[15]=1;b[16]=32;b[17]=8;
        for(int i=18;i<b.length;i+=4){b[i]=(byte)color;b[i+3]=(byte)255;}
        return b;
    }
    private static void add(ZipOutputStream zip,String name,byte[] data)throws IOException{
        zip.putNextEntry(new ZipEntry(name));zip.write(data);zip.closeEntry();
    }
    private static void skin(ZipOutputStream zip,String path,boolean rof,int color,String issue)throws IOException{
        byte[] pixels=sheet(color);
        String prefix=rof?"STN_":"";
        for(int id=1;id<=16;id++){
            for(int k=1;k<=CompanionStoneArt.sheets(id);k++){
                String name=CompanionStoneArt.sheetName(id,k,rof);
                if(id==1&&k==1&&issue.equals("duplicate"))add(zip,path+prefix+"Warrior01.tga",pixels);
                if(id==1&&k==1&&issue.equals("mixed"))add(zip,"other/"+name,pixels);
                else if(id==1&&k==1&&issue.equals("corrupt"))add(zip,path+name,new byte[100]);
                else add(zip,path+name,pixels);
            }
        }
        add(zip,path+"EQUI.xml","Never install".getBytes());
        add(zip,path+"unrelated.tga",pixels);
        add(zip,path+prefix+"dragitem1.tga",pixels);
        add(zip,path+prefix+"gemicons01.tga",pixels);
        if(issue.equals("bad-icon"))add(zip,path+prefix+"dragitem2.tga",new byte[20]);
        if(issue.equals("large"))add(zip,path+prefix+"dragitem2.tga",new byte[2*1024*1024]);
        if(issue.equals("traversal"))add(zip,"../client/current/eqgame.exe",new byte[]{1});
    }
    private static byte[] archive(boolean rof,String issue)throws IOException{
        ByteArrayOutputStream b=new ByteArrayOutputStream();
        try(ZipOutputStream z=new ZipOutputStream(b)){
            if(issue.equals("nested"))add(z,"StoneUI-variant.zip",archive(true,""));
            else {
                skin(z,"uifiles/stone169/",rof,rof?23:37,issue);
                if(issue.equals("two"))skin(z,"uifiles/stone43/",rof,77,"");
            }
        }
        return b.toByteArray();
    }
    private static void expect(boolean ok){if(!ok)throw new AssertionError("Unexpected import state");}
    private static void reject(File work,File cache,byte[] bytes)throws IOException{
        try{
            CompanionArtImport.install(work,cache,new ByteArrayInputStream(bytes));
            throw new AssertionError("Invalid art was accepted");
        }catch(IOException expected){}
    }
    public static void main(String[] args)throws Exception{
        File cache=Files.createDirectory(Paths.get(args[0],"cache")).toFile();
        File work=Files.createDirectory(Paths.get(args[0],"world")).toFile();
        Path root=work.toPath(),live=root.resolve("companion-art");
        Path game=Files.createDirectories(root.resolve("client/current")).resolve("eqgame.exe");
        Files.write(game,new byte[]{5,6,7});
        expect(CompanionArtImport.install(work,cache,new ByteArrayInputStream(archive(true,"two")))==28);
        expect(CompanionArtImport.installed(work));
        expect(!Files.exists(live.resolve("EQUI.xml"))&&!Files.exists(live.resolve("unrelated.tga")));
        expect(Files.readAllBytes(live.resolve("STN_dragitem1.tga"))[18]==23);
        expect(Files.readAllBytes(live.resolve("STN_bard01.tga"))[18]==23);
        for(int i=1;i<=16;i++)expect(CompanionStoneArt.loadAnimation(work,i)!=null);
        for(String issue:new String[]{"corrupt","duplicate","mixed","bad-icon","large","traversal"}){
            reject(work,cache,archive(false,issue));
            expect(!CompanionArtImport.needsRecovery(work));
            expect(Files.exists(live.resolve("STN_warrior01.tga")));
        }
        byte[] original=archive(false,"");
        reject(work,cache,Arrays.copyOf(original,original.length/2));
        Thread.currentThread().interrupt();
        reject(work,cache,original);
        Thread.interrupted();
        expect(Files.exists(live.resolve("STN_warrior01.tga")));
        // An interrupted swap must bring back the last validated texture set.
        Files.move(live,root.resolve(".companion-art-previous"));
        Files.createDirectory(root.resolve(".companion-art-stage"));
        CompanionArtImport.recover(work);
        expect(Files.exists(live.resolve("STN_warrior01.tga")));
        Path link=live.resolve("dragitem99.tga");
        Files.createSymbolicLink(link,game);
        reject(work,cache,original);Files.delete(link);
        expect(CompanionArtImport.install(work,cache,new ByteArrayInputStream(original))==28);
        expect(Files.exists(live.resolve("dragitem1.tga"))&&!Files.exists(live.resolve("STN_dragitem1.tga")));
        expect(CompanionArtImport.install(work,cache,new ByteArrayInputStream(archive(true,"nested")))==28);
        expect(Files.exists(live.resolve("STN_dragitem1.tga")));
        CompanionArtImport.clear(work);
        expect(!CompanionArtImport.installed(work)&&!CompanionArtImport.needsRecovery(work));
        expect(Arrays.equals(Files.readAllBytes(game),new byte[]{5,6,7}));
        expect(cache.list().length==0);
    }
}
