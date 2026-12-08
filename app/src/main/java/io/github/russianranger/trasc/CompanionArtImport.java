package io.github.russianranger.trasc;

import java.io.*;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.*;
import java.util.*;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

import static java.nio.file.LinkOption.NOFOLLOW_LINKS;
import static java.nio.file.StandardCopyOption.ATOMIC_MOVE;

/** Extract only art for the secondary display. Never install EQ UI files or execute skin XML. */
final class CompanionArtImport {
    private CompanionArtImport() {}
    private static final long MAX_ZIP=448L<<20, MAX_NESTED=128L<<20, MAX_ART=240L<<20;
    private static final int MAX_ENTRIES=12000, MAX_TEXTURE=1536*1024;
    private static final String LIVE="companion-art", STAGE=".companion-art-stage",
            PREVIOUS=".companion-art-previous", REMOVED=".companion-art-removed";
    private static final Pattern ICON=Pattern.compile(
        "(?:dragitem(?:[1-9]|[1-9][0-9]|1[0-6][0-9]|17[0-8])|spells0[1-7]|gemicons0[1-3]|spell_icons)\\.(?:tga|dds)");
    private static final Set<String> SHEETS=new HashSet<>();
    static {
        for(int id=1;id<=16;id++)for(int i=1;i<=CompanionStoneArt.sheets(id);i++)
            SHEETS.add(CompanionStoneArt.sheetName(id,i,false));
    }

    private static final class Skin {
        final boolean rof;
        final Map<String,ZipEntry> files=new TreeMap<>();
        Skin(boolean rof){this.rof=rof;}
        boolean complete(){return files.keySet().containsAll(SHEETS);}
    }
    private static String bare(String name){return name.startsWith("stn_")?name.substring(4):name;}
    private static boolean texture(String name){return SHEETS.contains(name)||ICON.matcher(name).matches();}

    private static void check() throws InterruptedIOException {
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("Artwork import canceled.");
    }
    private static void copy(InputStream in, Path target,long max,ZipEntry entry)throws IOException {
        byte[] buf=new byte[65536];long total=0;
        CRC32 crc=new CRC32();
        try(OutputStream out=Files.newOutputStream(target,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)){
            while(true){
                check();
                int count=in.read(buf);
                if(count<0)break;
                if(count==0||count>max-total)throw new IOException("Artwork exceeds the supported size.");
                if(entry!=null)crc.update(buf,0,count);
                out.write(buf,0,count);total+=count;
            }
        }
        if(entry!=null&&(total!=entry.getSize()||crc.getValue()!=entry.getCrc()))
            throw new IOException("Incomplete or damaged artwork in this ZIP.");
    }

    /** Plain TGA or DDS icon sheets. Animated class sheets are fully decoded again before activation. */
    private static void validateSprite(Path p,boolean dds)throws IOException {
        long size=Files.size(p);
        byte[] header=new byte[dds?128:18];
        try(DataInputStream in=new DataInputStream(Files.newInputStream(p))){in.readFully(header);}
        ByteBuffer data=ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN);
        int w=dds?data.getInt(16):data.getShort(12),h=dds?data.getInt(12):data.getShort(14);
        if((w!=256&&w!=512)||h!=w)throw new IOException("Unexpected sprite sheet dimensions.");
        if(dds){
            int format=data.getInt(84);
            boolean compressed=format==0x31545844||format==0x33545844||format==0x35545844;
            int bits=data.getInt(88);
            if(data.getInt(0)!=0x20534444||data.getInt(4)!=124||data.getInt(76)!=32||
                    (!compressed&&(format!=0||(bits!=24&&bits!=32)))||
                    size<128+(compressed?w*h/(format==0x31545844?2:1):w*h*(bits/8)))
                throw new IOException("Unsupported DDS icon texture.");
        }else{
            int bits=header[16]&255;
            if(header[1]!=0||header[2]!=2||(bits!=24&&bits!=32)||size<18+(header[0]&255)+w*h*(bits/8))
                throw new IOException("Unsupported TGA icon texture.");
        }
    }

    // Bound the central index before ZipFile allocates it. Both supported formats fit
    // standard single-disk ZIP. A small APK process must never buffer the whole archive.
    private static void checkDirectory(Path archive)throws IOException {
        try(RandomAccessFile file=new RandomAccessFile(archive.toFile(),"r")){
            long length=file.length();
            byte[] tail=new byte[(int)Math.min(length,65535+22)];
            file.seek(length-tail.length);file.readFully(tail);
            ByteBuffer b=ByteBuffer.wrap(tail).order(ByteOrder.LITTLE_ENDIAN);
            for(int i=tail.length-22;i>=0;i--){
                if(b.getInt(i)!=0x06054b50||i+22+(b.getShort(i+20)&65535)!=tail.length)continue;
                int count=b.getShort(i+10)&65535;
                long bytes=b.getInt(i+12)&0xffffffffL,offset=b.getInt(i+16)&0xffffffffL;
                if(b.getInt(i+4)!=0||count!=(b.getShort(i+8)&65535)||count>MAX_ENTRIES||
                        bytes>10*1024*1024||offset+bytes!=length-tail.length+i)
                    throw new IOException("Choose a single StoneUI ZIP with a smaller file list.");
                return;
            }
        }
        throw new IOException("Choose a complete, unencrypted StoneUI ZIP.");
    }

    private static int extract(Path archive,Path stage,Path scratch,boolean allowNested)throws IOException {
        checkDirectory(archive);
        try(ZipFile zip=new ZipFile(archive.toFile())){
            if(zip.size()>MAX_ENTRIES)throw new IOException("Too many files in the artwork ZIP.");
            Map<String,Skin> skins=new TreeMap<>();
            List<ZipEntry> nested=new ArrayList<>();
            Enumeration<? extends ZipEntry> entries=zip.entries();
            while(entries.hasMoreElements()){
                check();
                ZipEntry e=entries.nextElement();
                if(e.isDirectory())continue;
                String path=e.getName();
                if(path.length()>768||path.indexOf('\\')>=0||path.indexOf('\0')>=0||
                        path.startsWith("/")||path.indexOf(':')>=0||("/"+path+"/").contains("/../"))
                    throw new IOException("Unsafe entry in the artwork ZIP.");
                int slash=path.lastIndexOf('/');
                String folder=path.substring(0,slash+1),name=path.substring(slash+1).toLowerCase(Locale.ROOT);
                if(folder.startsWith("__MACOSX/")||name.startsWith("._"))continue;
                if(allowNested&&name.endsWith(".zip")&&name.contains("stone")&&e.getSize()>0&&e.getSize()<=MAX_NESTED){
                    nested.add(e);continue;
                }
                String file=bare(name);
                if(!texture(file))continue;
                boolean rof=name.startsWith("stn_");
                Skin skin=skins.computeIfAbsent((rof?"0":"1")+folder,ignored->new Skin(rof));
                if(skin.files.put(file,e)!=null)throw new IOException("Duplicate art sheet in a StoneUI folder.");
            }
            Skin best=null;
            for(Skin skin:skins.values()){
                if(skin.complete()&&(best==null||skin.files.size()>best.files.size()))best=skin;
            }
            if(best==null){
                if(!nested.isEmpty()){
                    // Some all-class distributions wrap each complete skin in its own ZIP.
                    // Expand a single candidate to private scratch with no recursive ZIP traversal.
                    nested.sort(Comparator.comparing(ZipEntry::getName));
                    ZipEntry entry=nested.get(0);
                    Path inner=scratch.resolve("skin.zip");
                    try(InputStream in=zip.getInputStream(entry)){copy(in,inner,entry.getSize(),entry);}
                    return extract(inner,stage,scratch,false);
                }
                throw new IOException("Choose a StoneUI ZIP with all 16 class animations together in one skin.");
            }
            long remaining=MAX_ART;
            for(Map.Entry<String,ZipEntry> item:best.files.entrySet()){
                String name=item.getKey();
                ZipEntry e=item.getValue();
                if(e.getSize()<=0||e.getSize()>MAX_TEXTURE||e.getSize()>remaining)
                    throw new IOException("A StoneUI texture is missing or too large.");
                remaining-=e.getSize();
                // Never use the ZIP's path, even for textures. Names are ASCII allowlisted above.
                Path dest=stage.resolve((best.rof?"STN_":"")+name);
                try(InputStream in=zip.getInputStream(e)){copy(in,dest,e.getSize(),e);}
                if(!SHEETS.contains(name))validateSprite(dest,name.endsWith(".dds"));
            }
            for(int id=1;id<=16;id++){
                check();
                if(CompanionStoneArt.readSet(stage,id,best.rof)==null)
                    throw new IOException("Invalid StoneUI animation for "+CompanionStoneArt.className(id)+".");
            }
            return best.files.size();
        }
    }

    /** Reserved folders may contain only the flat, private texture set. Refuse to follow links
     *  or remove unknown contents if another tool has edited the app's workspace. */
    private static boolean owned(Path dir)throws IOException {
        if(!Files.exists(dir,NOFOLLOW_LINKS))return false;
        if(!Files.isDirectory(dir,NOFOLLOW_LINKS))throw new IOException("Invalid companion art directory.");
        try(DirectoryStream<Path> entries=Files.newDirectoryStream(dir)){
            int count=0;
            for(Path file:entries){
                if(++count>512||!Files.isRegularFile(file,NOFOLLOW_LINKS)||
                        !texture(bare(file.getFileName().toString().toLowerCase(Locale.ROOT))))
                    throw new IOException("Unexpected files in the companion art directory.");
            }
        }
        return true;
    }
    private static void discard(Path dir)throws IOException {
        if(!owned(dir))return;
        try(DirectoryStream<Path> items=Files.newDirectoryStream(dir)){
            for(Path child:items)Files.delete(child);
        }
        Files.delete(dir);
    }
    private static void cleanup(Path dir){
        try{discard(dir);}catch(IOException ignored){/* Retry on the next import. */}
    }
    static boolean installed(File work){
        return Files.isDirectory(work.toPath().resolve(LIVE),NOFOLLOW_LINKS);
    }
    static boolean needsRecovery(File work){
        Path root=work.toPath();
        return Files.exists(root.resolve(PREVIOUS),NOFOLLOW_LINKS)||Files.exists(root.resolve(STAGE),NOFOLLOW_LINKS)
                ||Files.exists(root.resolve(REMOVED),NOFOLLOW_LINKS);
    }
    static synchronized void recover(File work)throws IOException {
        Path root=work.toPath();
        if(!Files.isDirectory(root,NOFOLLOW_LINKS))throw new IOException("World directory is unavailable.");
        Path old=root.resolve(PREVIOUS),live=root.resolve(LIVE);
        if(owned(old)){
            if(!owned(live))Files.move(old,live,ATOMIC_MOVE);
            else discard(old);
        }
        discard(root.resolve(STAGE));
        discard(root.resolve(REMOVED));
    }
    static synchronized void clear(File work)throws IOException {
        recover(work);
        Path live=work.toPath().resolve(LIVE),removed=work.toPath().resolve(REMOVED);
        check();
        if(owned(live)){Files.move(live,removed,ATOMIC_MOVE);cleanup(removed);}
    }

    static synchronized int install(File work, File cache, InputStream source)throws IOException {
        recover(work);
        Path root=work.toPath(),stage=root.resolve(STAGE),old=root.resolve(PREVIOUS),live=root.resolve(LIVE);
        Path scratch=Files.createTempDirectory(cache.toPath(),"companion-art-");
        try{
            Path archive=scratch.resolve("art.zip");
            copy(source,archive,MAX_ZIP,null);
            Files.createDirectory(stage);
            int total=extract(archive,stage,scratch,true);
            boolean prior=owned(live);
            check();
            if(prior)Files.move(live,old,ATOMIC_MOVE);
            try {
                Files.move(stage,live,ATOMIC_MOVE);
            } catch(IOException failure){
                if(prior)Files.move(old,live,ATOMIC_MOVE);
                throw failure;
            }
            cleanup(old);
            return total;
        }finally{
            cleanup(stage);
            try{
                Files.deleteIfExists(scratch.resolve("skin.zip"));
                Files.deleteIfExists(scratch.resolve("art.zip"));
                Files.deleteIfExists(scratch);
            }catch(IOException ignored){/* Android may reclaim unneeded cache files. */}
        }
    }
}
