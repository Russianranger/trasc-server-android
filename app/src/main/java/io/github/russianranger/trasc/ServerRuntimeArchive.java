package io.github.russianranger.trasc;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Content-addressed installer shared by worlds using the same dependency image. */
final class ServerRuntimeArchive {
    final String family, version, sha256, url, filename;
    final long bytes;
    private final File directory, retained;

    ServerRuntimeArchive(File directory,String family,String version,String sha256,long bytes,String url,String asset) throws IOException {
        if (!("custom".equals(family) || "traditional".equals(family)) || !version.matches("[A-Za-z0-9._-]{1,64}")
                || !sha256.matches("[a-f0-9]{64}") || bytes<=0 || bytes>4L*1024*1024*1024
                || !"runtime-arm64.tar.gz".equals(asset)
                || !url.matches("https://github[.]com/Russianranger/trasc-server-android/releases/download/[A-Za-z0-9._-]+/runtime-arm64[.]tar[.]gz"))
            throw new IOException("Invalid runtime lock in this launcher");
        this.directory=directory;
        this.family=family;
        this.version=version;
        this.sha256=sha256;
        this.bytes=bytes;
        this.url=url;
        filename="TRASC-"+family+"-"+version+"-"+sha256.substring(0,12)+"-arm64.tar.gz";
        retained=new File(directory,sha256+".tar.gz");
    }

    static String imageFamily(String family) throws IOException {
        if ("takp".equals(family) || "traditional".equals(family)) return "traditional";
        if ("custom".equals(family)) return "custom";
        throw new IOException("Unknown server runtime family");
    }

    boolean available() {
        // Only a completed, hash-verified transfer publishes this name. Recheck all bytes on use.
        return Files.isRegularFile(retained.toPath(),LinkOption.NOFOLLOW_LINKS) && retained.length()==bytes;
    }

    interface Progress { void bytes(long copied); }

    private static final class Mismatch extends IOException {
        Mismatch(String message){super(message);}
    }

    private void transfer(InputStream in,OutputStream out,Progress progress) throws IOException {
        MessageDigest digest;
        try {digest=MessageDigest.getInstance("SHA-256");}
        catch(NoSuchAlgorithmException impossible){throw new AssertionError(impossible);}
        byte[] block=new byte[256*1024];
        long total=0,nextReport=0;
        int n;
        while ((n=in.read(block))!=-1) {
            if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException("Runtime archive transfer interrupted");
            if (bytes-total<n) throw new Mismatch("Archive is larger than the selected runtime. Choose "+filename);
            digest.update(block,0,n);
            if(out!=null)out.write(block,0,n);
            total+=n;
            if(total>=nextReport){progress.bytes(total);nextReport=total+4L*1024*1024;}
        }
        if(total!=bytes || !MessageDigest.isEqual(decodeHash(),digest.digest()))
            throw new Mismatch("Runtime archive does not match the selected release. Choose "+filename);
        progress.bytes(total);
    }

    private byte[] decodeHash() {
        byte[] result=new byte[32];
        for(int i=0;i<result.length;i++)result[i]=(byte)Integer.parseInt(sha256.substring(2*i,2*i+2),16);
        return result;
    }

    File retain(InputStream in,Progress progress) throws IOException {
        Files.createDirectories(directory.toPath());
        if(available()){
            File existing=null;
            try {existing=verifyRetained(n->{});}catch(Mismatch damaged){/* Replace from the incoming stream. */}
            if(existing!=null){
                transfer(in,null,progress);
                return existing;
            }
        }
        // One RuntimeManager operation owns this image at a time. Clear an interrupted transfer before budgeting space.
        File partial=new File(directory,sha256+".part");
        Files.deleteIfExists(partial.toPath());
        if(directory.getUsableSpace()-64L*1024*1024 < bytes)throw new IOException("Free space for the compressed runtime archive and try again");
        try {
            try(FileOutputStream out=new FileOutputStream(partial)) {
                transfer(in,out,progress);
                out.getFD().sync();
            }
            Files.move(partial.toPath(),retained.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
            SessionArchive.syncDirectory(directory);
            return retained;
        } finally {Files.deleteIfExists(partial.toPath());}
    }

    File verifyRetained(Progress progress) throws IOException {
        if(!available())throw new IOException("Use Download runtime archive or import the matching archive first");
        try(InputStream in=new FileInputStream(retained)) {transfer(in,null,progress);}
        catch(Mismatch error){
            // Take a failed cache entry out of circulation so that Download can repair it.
            Files.deleteIfExists(retained.toPath());
            throw error;
        }
        return retained;
    }
}
