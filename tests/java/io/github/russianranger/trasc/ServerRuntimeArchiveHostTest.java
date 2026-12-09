package io.github.russianranger.trasc;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Arrays;

/** The same staging, size, hash, and activation logic runs on SAF and HTTP imports. */
public final class ServerRuntimeArchiveHostTest {
    interface Task { void run() throws Exception; }
    private static void rejected(Task task)throws Exception{
        try {task.run();throw new AssertionError("Unexpected archive accepted");}
        catch(IOException expected){}
    }

    private static String hash(byte[] data)throws Exception{
        StringBuilder result=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(data))result.append(String.format("%02x",b&255));
        return result.toString();
    }

    public static void main(String[] args)throws Exception{
        File base=Files.createTempDirectory("server-runtime-test").toFile();
        try{
            byte[] bytes=new byte[2*1024*1024+3];
            for(int i=0;i<bytes.length;i++)bytes[i]=(byte)(i*7);
            String sha=hash(bytes);
            String asset="runtime-arm64.tar.gz";
            String url="https://github.com/Russianranger/trasc-server-android/releases/download/runtime-traditional-abc/"+asset;
            ServerRuntimeArchive image=new ServerRuntimeArchive(base,"traditional","traditional-1.0",sha,bytes.length,url,asset);
            if(image.available())throw new AssertionError("Empty store reported ready");
            File installer=image.retain(new ByteArrayInputStream(bytes),n->{});
            if(!image.available()||!installer.equals(image.verifyRetained(n->{})))throw new AssertionError("Verified archive unavailable");
            byte[] damaged=bytes.clone();damaged[0]++;
            rejected(()->image.retain(new ByteArrayInputStream(damaged),n->{}));
            rejected(()->image.retain(new ByteArrayInputStream(Arrays.copyOf(bytes,bytes.length-1)),n->{}));
            rejected(()->image.retain(new ByteArrayInputStream(Arrays.copyOf(bytes,bytes.length+1)),n->{}));
            rejected(()->image.retain(new InputStream(){
                @Override public int read()throws IOException{throw new IOException("Lost SD card");}
            },n->{}));
            if(!Arrays.equals(bytes,Files.readAllBytes(installer.toPath())))throw new AssertionError("Failed import replaced retained archive");
            if(base.list().length!=1)throw new AssertionError("Incomplete transfer left in archive store");
            Files.write(installer.toPath(),damaged);
            rejected(()->image.verifyRetained(n->{}));
            if(image.available())throw new AssertionError("Tampered file advertised after verification");
            image.retain(new ByteArrayInputStream(bytes),n->{});
            ServerRuntimeArchive fresh=new ServerRuntimeArchive(base,"traditional","traditional-1.0",sha,bytes.length,url,asset);
            if(!fresh.verifyRetained(n->{}).equals(installer))throw new AssertionError("Restart lost archive");
            rejected(()->new ServerRuntimeArchive(base,"traditional","../unsafe",sha,bytes.length,url,asset));
            rejected(()->new ServerRuntimeArchive(base,"traditional","1.0",sha,bytes.length,"http://example.org",asset));
            System.out.println("PASS immutable runtime archive import, corruption detection, interrupted transfer, recovery and reuse");
        } finally{SessionArchive.removeTree(base);}
    }
}
