package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import static io.github.russianranger.trasc.LonInputTransfer.*;

/** Metadata scan, then a bounded read-only transfer into a new private tree.
 * No Android path, storage permission or write access to the source is required. */
final class InitialClient {
    interface Tick { void progress(long bytes) throws IOException; }
    interface Reader { InputStream open(Entry entry) throws IOException; }
    static final long GIB=1L<<30;
    final String profile;
    private final TreeMap<String,Entry> files=new TreeMap<>();
    private final Map<String,String> names=new HashMap<>();
    private final Set<String> seen=new HashSet<>();
    long bytes;
    private InitialClient(String profile)throws IOException {
        if(!Arrays.asList("custom","traditional","takp").contains(profile))throw new IOException("Select a built-in world");
        this.profile=profile;
    }
    static void segment(String name)throws IOException {
        validName(name);
        if(name.contains(":")||name.endsWith(".")||name.endsWith(" "))throw new IOException("Unsupported client filename");
    }
    private void add(String path,Entry e)throws IOException {
        if(path.length()>2048||e.size<0||e.size>MAX_BYTES-bytes||files.size()>=MAX_FILES)
            throw new IOException("Client is too large or file sizes are unavailable. Choose a local ZIP or game folder.");
        String[] parts=path.split("/",-1);
        if(parts.length>MAX_DEPTH)throw new IOException("Too many client subfolders");
        String prefix="";
        for(int i=0;i<parts.length;i++){
            segment(parts[i]);
            prefix+=parts[i];
            String kind=i==parts.length-1?"":"/";
            String previous=names.putIfAbsent(prefix.toLowerCase(Locale.ROOT),prefix+kind);
            if(previous!=null&&(kind.isEmpty()||!previous.equals(prefix+kind)))
                throw new IOException("Ambiguous client paths in "+path);
            prefix+="/";
        }
        files.put(path,e);bytes+=e.size;
    }
    Map<String,Entry> entries(){return Collections.unmodifiableMap(files);}
    static InitialClient disk(String profile,Path root,boolean installed)throws IOException {
        InitialClient plan=new InitialClient(profile);
        if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS))throw new IOException("Choose a local client directory");
        Files.walkFileTree(root,new SimpleFileVisitor<Path>(){
            public FileVisitResult preVisitDirectory(Path p,java.nio.file.attribute.BasicFileAttributes a)throws IOException {
                if(plan.seen.size()>=MAX_DIRECTORIES||root.relativize(p).getNameCount()>MAX_DEPTH)
                    throw new IOException("Too many client directories");
                plan.seen.add(p.toString());return FileVisitResult.CONTINUE;
            }
            public FileVisitResult visitFile(Path p,java.nio.file.attribute.BasicFileAttributes a)throws IOException {
                if(!a.isRegularFile()||a.isSymbolicLink())throw new IOException("Linked or special file in game folder");
                String relative=root.relativize(p).toString();
                if(relative.equalsIgnoreCase(".trasc-sd-index")||relative.equalsIgnoreCase("trasc-client.json")){
                    if(!installed)throw new IOException("Select a complete exported game folder or a clean client.");
                } else plan.add(relative,new Entry(relative,p.getFileName().toString(),false,a.size(),a.lastModifiedTime().toMillis()));
                return FileVisitResult.CONTINUE;
            }
        });
        plan.validate();
        return plan;
    }
    static InitialClient folder(String profile,Documents docs,Entry root)throws IOException {
        InitialClient plan=new InitialClient(profile);
        if(!root.directory)throw new IOException("Choose the game folder");
        plan.walk(docs,root,"",0);
        plan.validate();
        return plan;
    }
    private void walk(Documents docs,Entry dir,String path,int depth)throws IOException {
        if(depth>MAX_DEPTH||!seen.add(dir.id)||seen.size()>MAX_DIRECTORIES)
            throw new IOException("Repeated or too many subfolders");
        List<Entry> entries=docs.children(dir);
        if(depth==0&&!entries.stream().anyMatch(e->!e.directory&&"eqgame.exe".equalsIgnoreCase(e.name)))
            throw new IOException("Select the game folder that contains eqgame.exe, not the SD card root.");
        for(Entry e:entries) {
            segment(e.name);
            if(e.directory)walk(docs,e,path+e.name+"/",depth+1);
            else add(path+e.name,e);
        }
    }
    static InitialClient archive(String profile,ZipFile zip)throws IOException {
        InitialClient plan=new InitialClient(profile);
        if(zip.size()>MAX_FILES+MAX_DIRECTORIES)throw new IOException("Too many ZIP entries");
        String prefix=null;
        Enumeration<? extends ZipEntry> it=zip.entries();
        while(it.hasMoreElements()){
            ZipEntry e=it.nextElement();
            String name=e.getName();
            if(name.length()>2048||name.startsWith("/")||name.contains("\\")||name.contains("//"))
                throw new IOException("Invalid client ZIP path");
            for(String part:name.split("/"))segment(part);
            if(e.isDirectory()||name.startsWith("__MACOSX/"))continue;
            int index=name.lastIndexOf('/')+1;
            if(name.substring(index).equalsIgnoreCase("eqgame.exe")){
                if(prefix!=null)throw new IOException("Choose a ZIP containing only one client");
                prefix=name.substring(0,index);
            }
        }
        if(prefix==null)throw new IOException("The ZIP is missing eqgame.exe");
        it=zip.entries();
        while(it.hasMoreElements()){
            ZipEntry e=it.nextElement();
            String name=e.getName();
            if(e.isDirectory()||!name.startsWith(prefix)||name.startsWith("__MACOSX/"))continue;
            if(e.getCrc()<0)throw new IOException("Missing ZIP entry checksum");
            plan.add(name.substring(prefix.length()),new Entry(name,name,false,e.getSize(),e.getCrc()));
        }
        plan.validate();
        return plan;
    }
    private void validate()throws IOException {
        HashSet<String> root=new HashSet<>();
        for(Map.Entry<String,Entry> f:files.entrySet()){
            if(f.getValue().size>0&&!f.getKey().contains("/"))root.add(f.getKey().toLowerCase(Locale.ROOT));
        }
        boolean mac=root.contains("eqmac.exe");
        if(mac!=profile.equals("takp"))throw new IOException(mac?"Select TAKP for this client.":"Choose a TAKP 2.1 or 2.2 client with eqmac.exe.");
        if(!root.contains("eqgame.exe")||root.stream().noneMatch(n->n.endsWith(".s3d")||!mac&&n.endsWith(".eqg")))
            throw new IOException("Choose the full game folder with eqgame.exe and its zone and model files.");
        if(mac&&(!root.containsAll(Arrays.asList("eqmain.dll","eqgfx_dx8.dll","eqstr_en.txt"))
                ||!root.contains("spells_en.txt")&&!root.contains("spells_us.txt")))
            throw new IOException("Select the complete Windows TAKP 2.1 or 2.2 game folder with its DLLs and spell data.");
        if(names.containsKey("trasc-client.json")||names.containsKey(".trasc-sd-index"))throw new IOException("Choose the original game files. For a saved world use Restore a backup.");
    }
    long required(){return 2*bytes+(profile.equals("custom")?14:10)*GIB;}
    int count(){return files.size();}
    String stamp(){
        java.security.MessageDigest d=StorageFiles.digest();
        StorageFiles.hash(d,profile);
        for(Map.Entry<String,Entry> f:files.entrySet()){
            Entry e=f.getValue();
            StorageFiles.hash(d,f.getKey());StorageFiles.hash(d,e.id);
            StorageFiles.hash(d,Long.toString(e.size));StorageFiles.hash(d,Long.toString(e.modified));
        }
        return StorageFiles.hex(d.digest());
    }
    void copy(Path destination,Reader reader,boolean archive,Tick tick)throws IOException {
        Files.createDirectory(destination);
        byte[] buffer=new byte[256*1024];
        long written=0;
        for(Map.Entry<String,Entry> f:files.entrySet()){
            Entry entry=f.getValue();
            Path path=destination.resolve(f.getKey());
            if(!path.normalize().startsWith(destination))throw new IOException("Unsafe client path");
            Files.createDirectories(path.getParent());
            CRC32 crc=new CRC32();
            long size=0;
            try(InputStream input=reader.open(entry);OutputStream output=Files.newOutputStream(path,StandardOpenOption.CREATE_NEW)){
                if(input==null)throw new IOException("Cannot open client file");
                for(int n;(n=input.read(buffer))!=-1;){
                    if(n==0)throw new IOException("Client transfer stalled");
                    size+=n;
                    if(size>entry.size)throw new IOException("Source file grew during import");
                    output.write(buffer,0,n);
                    if(archive)crc.update(buffer,0,n);
                    written+=n;tick.progress(written);
                }
            }
            if(size!=entry.size||archive&&crc.getValue()!=entry.modified)
                throw new IOException("Short or damaged client file. Recheck "+f.getKey());
        }
        if(written!=bytes)throw new IOException("Client transfer incomplete");
    }
}
