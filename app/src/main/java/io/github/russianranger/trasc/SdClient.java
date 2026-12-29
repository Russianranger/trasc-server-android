package io.github.russianranger.trasc;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.security.MessageDigest;
import java.util.*;
import static java.nio.file.LinkOption.NOFOLLOW_LINKS;
import static java.nio.file.StandardOpenOption.*;
import static io.github.russianranger.trasc.LonInputTransfer.*;

/**
 * A catalog travels with the world. The card path is a local picker grant,
 * outside the archive and keyed by catalog digest. No filesystem links to
 * shared storage ever enter the profile, checkpoint or cleanup walkers.
 */
final class SdClient {
    static final String INDEX=".trasc-sd-index";
    static final int LIMIT=32*1024*1024;
    static final String BASE="TRASC-RoF2-original.bin";
    private static final String ROF2_SHA="4a456734af62b465660610794780e48ac3b0161f7b96e13aee86267c45ea49a3";
    private static final byte[] MAGIC="TRASC-SD1 ".getBytes(StandardCharsets.US_ASCII);
    static final class Asset {
        final String name,hash;
        final long size;
        Asset(String name,String hash,long size){this.name=name;this.hash=hash;this.size=size;}
        byte[] marker(){return ("TRASC-SD1 "+hash+"\n").getBytes(StandardCharsets.US_ASCII);}
    }
    final String profile;
    final Path work,game;
    final SortedMap<String,Asset> assets=new TreeMap<>();
    private final InitialClient.Tick tick;
    private final byte[] buffer=new byte[BUFFER_BYTES];
    long bytes,done;
    String id;
    SdClient(Path w,String family,InitialClient.Tick progress)throws IOException {
        if(!Arrays.asList("custom","traditional","takp").contains(family))throw new IOException("Choose a built-in world");
        work=w;profile=family;game=w.resolve("client/current");tick=progress;
        if(Files.isSymbolicLink(w)||Files.isSymbolicLink(w.resolve("client"))||Files.isSymbolicLink(game))
            throw new IOException("Invalid private client directory");
    }
    static boolean eligible(String path) {
        String p=path.toLowerCase(Locale.ROOT);
        if(p.equals("gequip5.s3d")||p.equals("global6_chr.s3d"))return false;
        if(p.contains("/")&&!p.startsWith("sounds/")&&!p.startsWith("music/")&&!p.startsWith("audio/")
                &&!p.startsWith("textures/")&&!p.startsWith("environment/"))return false;
        return p.endsWith(".s3d")||p.endsWith(".eqg")||p.endsWith(".pfs")||p.endsWith(".dds")
            ||p.endsWith(".mp3")||p.endsWith(".ogg")||p.endsWith(".wav")||p.endsWith(".xmi");
    }
    static long bulk(InitialClient plan){
        long bytes=0;
        for(Map.Entry<String,Entry> e:plan.entries().entrySet())
            if(eligible(e.getKey()))bytes+=e.getValue().size;
        return bytes;
    }
    static long required(InitialClient plan){
        return plan.required()-2*bulk(plan)+2L*8192*plan.count()+2L*LIMIT;
    }
    static void checkRoot(Path dir)throws IOException {
        if(!dir.isAbsolute()||dir.getParent()==null||!dir.normalize().equals(dir)
                ||!Files.isDirectory(dir,NOFOLLOW_LINKS)||!dir.toRealPath().equals(dir)||!Files.isReadable(dir))
            throw new IOException("Insert the card, check All files access or relink the client folder.");
    }
    static Path safe(Path root,String name)throws IOException {
        Path p=root;
        if(name.length()>2048||name.indexOf('\t')>=0)throw new IOException("Invalid asset name");
        String[] segments=name.split("/",-1);
        if(segments.length>MAX_DEPTH)throw new IOException("Too many client subfolders");
        for(String part:segments){
            InitialClient.segment(part);p=p.resolve(part);
            if(Files.isSymbolicLink(p))throw new IOException("Unsafe link in game folder");
        }
        return p;
    }
    static BasicFileAttributes info(Path p)throws IOException {
        if(!Files.isRegularFile(p,NOFOLLOW_LINKS))
            throw new IOException("Missing "+p.getFileName()+". Check the card or relink your client.");
        return Files.readAttributes(p,BasicFileAttributes.class,NOFOLLOW_LINKS);
    }
    private static byte[] small(Path p,int max)throws IOException {
        long length=info(p).size();
        if(length>max)throw new IOException("Oversized storage record");
        byte[] data=new byte[(int)length];
        try(DataInputStream in=new DataInputStream(Files.newInputStream(p,READ,NOFOLLOW_LINKS))){
            in.readFully(data);
            if(in.read()!=-1)throw new IOException("Storage record changed");
        }
        return data;
    }
    private static String hex(byte[] data){
        char[] digits="0123456789abcdef".toCharArray(),out=new char[data.length*2];int i=0;
        for(byte value:data){out[i++]=digits[(value&255)>>4];out[i++]=digits[value&15];}
        return new String(out);
    }
    private static void ensure(Path p)throws IOException {
        if(!Files.exists(p,NOFOLLOW_LINKS))Files.createDirectory(p);
        if(!Files.isDirectory(p,NOFOLLOW_LINKS))throw new IOException("Invalid storage directory");
    }
    private static void sync(Path dir)throws IOException {
        try(java.nio.channels.FileChannel f=java.nio.channels.FileChannel.open(dir,READ)){f.force(true);}
    }
    private static void replace(Path path,byte[] data)throws IOException {
        Path temp=Files.createTempFile(path.getParent(),".sd-",".tmp");
        try{
            Files.write(temp,data,WRITE,TRUNCATE_EXISTING,SYNC);
            Files.move(temp,path,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
            sync(path.getParent());
        }finally{Files.deleteIfExists(temp);}
    }
    private String stream(Path in,Path out,long length)throws IOException {
        BasicFileAttributes start=info(in);
        if(start.size()!=length)throw new IOException("Unexpected size for "+in.getFileName()+". Recheck the selected folder.");
        MessageDigest hash=StorageFiles.digest();long size=0;
        try(InputStream input=Files.newInputStream(in,READ,NOFOLLOW_LINKS);
            OutputStream output=out==null?null:Files.newOutputStream(out,CREATE_NEW,WRITE)){
            int n;
            while((n=input.read(buffer))!=-1){
                if(n==0||(size+=n)>length)throw new IOException("Source file changed or stalled");
                hash.update(buffer,0,n);
                if(output!=null)output.write(buffer,0,n);
                done+=n;tick.progress(done);
            }
        }
        BasicFileAttributes end=info(in);
        if(size!=length||end.size()!=length||!start.lastModifiedTime().equals(end.lastModifiedTime()))
            throw new IOException("File changed during verification. Retry with a stable client.");
        return hex(hash.digest());
    }
    private void verify(Path p,Asset a)throws IOException {
        if(!stream(p,null,a.size).equals(a.hash))
            throw new IOException(a.name+" changed. Relink the matching game folder.");
    }
    private void add(Asset a)throws IOException {
        if(!eligible(a.name)||a.size<=0||a.size>MAX_BYTES-bytes||assets.size()>=MAX_FILES
                ||a.hash.length()!=64||!a.hash.matches("[a-f0-9]{64}")||assets.put(a.name,a)!=null)
            throw new IOException("Invalid linked client inventory");
        bytes+=a.size;
    }
    byte[] catalog()throws IOException {
        StringBuilder b=new StringBuilder("TRASC1 "+profile+"\n");
        for(Asset a:assets.values()){
            b.append(a.size).append('\t').append(a.hash).append('\t').append(a.name).append('\n');
            if(b.length()>LIMIT)throw new IOException("Client inventory is too large");
        }
        byte[] data=b.toString().getBytes(StandardCharsets.UTF_8);
        if(data.length>LIMIT||assets.isEmpty())throw new IOException("No usable zone or sound assets to link");
        id=hex(StorageFiles.digest().digest(data));
        return data;
    }
    boolean read(Path folder)throws IOException {
        Path index=folder.resolve(INDEX);
        if(!Files.exists(index,NOFOLLOW_LINKS))return false;
        byte[] data=small(index,LIMIT);
        try(BufferedReader input=new BufferedReader(new InputStreamReader(new ByteArrayInputStream(data),StandardCharsets.UTF_8))){
            if(!("TRASC1 "+profile).equals(input.readLine()))throw new IOException("Wrong world in client inventory");
            Set<String> folded=new HashSet<>();
            for(String line;(line=input.readLine())!=null;){
                String[] fields=line.split("\t",3);
                if(fields.length!=3||!folded.add(fields[2].toLowerCase(Locale.ROOT)))throw new IOException("Ambiguous client inventory");
                safe(folder,fields[2]);
                add(new Asset(fields[2],fields[1],Long.parseLong(fields[0])));
            }
        }catch(NumberFormatException e){throw new IOException("Invalid client asset size");}
        if(!Arrays.equals(data,catalog()))throw new IOException("Damaged client inventory");
        return true;
    }
    private Path record(String suffix)throws IOException {
        Path dir=work.resolve(".sd-links");
        ensure(dir);
        return dir.resolve(profile+"-"+id+suffix);
    }
    Path location()throws IOException {
        Path r=record(".folder");
        if(!Files.isRegularFile(r,NOFOLLOW_LINKS))throw new IOException("Relink the SD client in World storage.");
        Path p=Paths.get(new String(small(r,4096),StandardCharsets.UTF_8));
        checkRoot(p);return p;
    }
    private void remember(Path root)throws IOException {
        checkRoot(root);
        byte[] path=root.toString().getBytes(StandardCharsets.UTF_8);
        if(path.length>4096)throw new IOException("Selected folder path is too long.");
        Files.deleteIfExists(record(".stamp"));
        replace(record(".folder"),path);
    }
    private void checkedTimes(InitialClient plan)throws IOException {
        // The picker's scan and streamed checks must see the same source.
        MessageDigest stats=StorageFiles.digest();
        for(Asset a:assets.values()){
            Entry e=plan.entries().get(a.name);
            StorageFiles.hash(stats,a.name);
            StorageFiles.hash(stats,Long.toString(e.modified));
        }
        replace(record(".stamp"),stats.digest());
    }
    static String indexId(Path path)throws IOException {
        return hex(StorageFiles.digest().digest(small(path,LIMIT)));
    }
    private boolean marker(Path path,Asset a)throws IOException {
        long size=info(path).size();
        if(size==0)throw new IOException("Empty client asset. Check the installed files.");
        if(size!=a.marker().length)return false;
        byte[] data=small(path,128);
        if(Arrays.equals(data,a.marker()))return true;
        if(Arrays.equals(Arrays.copyOf(data,MAGIC.length),MAGIC))throw new IOException("Invalid linked asset reference");
        return false; // A real private replacement takes precedence.
    }
    // First setup creates only the profile-specific working set plus small regular-file references.
    void stage(InitialClient plan,Path card,Path output)throws IOException {
        checkRoot(card);
        Files.createDirectory(output);
        for(Map.Entry<String,Entry> item:plan.entries().entrySet()){
            String name=item.getKey();long size=item.getValue().size;
            Path src=safe(card,name),dest=output.resolve(name);
            Files.createDirectories(dest.getParent());
            if(size>0&&eligible(name)){
                Asset a=new Asset(name,stream(src,null,size),size);
                add(a);Files.write(dest,a.marker(),CREATE_NEW);
            }else stream(src,dest,size);
        }
        byte[] data=catalog();
        remember(card);
        checkedTimes(plan);
        Files.write(output.resolve(INDEX),data,CREATE_NEW,SYNC);
    }
    /** Exact match is required before we replace a single live file.
     * Move originals on the private volume. Android may prohibit hard links.
     * Journal first so an interrupted rename can always roll back to an
     * intact internal client, even if the card was removed. */
    void migrate(Path card)throws IOException {
        checkRoot(card);
        if(Files.exists(game.resolve(INDEX),NOFOLLOW_LINKS))throw new IOException("Use Relink client folder");
        InitialClient local=InitialClient.disk(profile,game,true);
        InitialClient external=InitialClient.disk(profile,card,false);
        for(Map.Entry<String,Entry> item:local.entries().entrySet()){
            String name=item.getKey();long length=item.getValue().size;
            if(!eligible(name)||length==0)continue;
            Entry other=external.entries().get(name);
            if(other==null||other.size!=length)throw new IOException("Different asset "+name+". Export this client first.");
            Asset a=new Asset(name,stream(safe(game,name),null,length),length);
            verify(safe(card,name),a);
            add(a);
        }
        byte[] data=catalog();
        remember(card);
        checkedTimes(external);
        Files.deleteIfExists(record(".tested"));
        if(work.toFile().getUsableSpace()<FREE_RESERVE+data.length+assets.size()*8192L)
            throw new IOException("Free some internal space for the asset references first.");
        tick.progress(done);
        Path dir=retained();
        ensure(dir.getParent());ensure(dir);
        try(DirectoryStream<Path> contents=Files.newDirectoryStream(dir)){
            if(contents.iterator().hasNext())throw new IOException("Earlier retained assets still exist. Keep them until recovery is resolved.");
        }
        Path pending=work.resolve(".sd-links/migrating");
        if(Files.exists(pending,NOFOLLOW_LINKS))throw new IOException("Restart TRASC to finish client recovery.");
        replace(pending,id.getBytes(StandardCharsets.US_ASCII));
        try{
            replace(game.resolve(INDEX),data);
            finishMigration();
            Files.delete(pending);sync(pending.getParent());
        }catch(IOException|RuntimeException error){
            try{recover(work,profile);}catch(IOException recovery){
                throw new IOException("Keep this profile and restart TRASC for client recovery. "+recovery.getMessage(),error);
            }
            throw error;
        }
    }
    private Path retained()throws IOException {
        Path base=work.resolve(".sd-retained");
        if(Files.isSymbolicLink(base)||Files.isSymbolicLink(base.resolve(id)))
            throw new IOException("Invalid retained directory");
        return base.resolve(id);
    }
    // No paths from the selected directory are used as private backup names.
    private Path original(Asset a)throws IOException {
        return retained().resolve(hex(StorageFiles.digest().digest(a.name.getBytes(StandardCharsets.UTF_8))));
    }
    private void finishMigration()throws IOException {
        Path dir=retained(),next=dir.resolve(".next");
        sync(dir.getParent());sync(work);
        for(Asset a:assets.values()){
            tick.progress(done);
            Path local=safe(game,a.name),backup=original(a);
            if(info(local).size()!=a.size||Files.exists(backup,NOFOLLOW_LINKS))
                throw new IOException("Private client changed during migration");
            Files.write(next,a.marker(),CREATE_NEW,WRITE,SYNC);
            Files.move(local,backup,StandardCopyOption.ATOMIC_MOVE);
            sync(dir);
            Files.move(next,local,StandardCopyOption.ATOMIC_MOVE);
            sync(local.getParent());
        }
        sync(dir);
    }
    static void recover(Path work,String profile)throws IOException {
        Path pending=work.resolve(".sd-links/migrating");
        if(!Files.exists(pending,NOFOLLOW_LINKS))return;
        SdClient sd=new SdClient(work,profile,n->{});
        if(Files.isSymbolicLink(pending.getParent()))throw new IOException("Invalid migration record");
        if(sd.read(sd.game)){
            if(!sd.id.equals(new String(small(pending,64),StandardCharsets.US_ASCII)))
                throw new IOException("Pending SD migration belongs to a different client.");
            Path dir=sd.retained();
            for(Asset a:sd.assets.values()){
                Path backup=sd.original(a),local=safe(sd.game,a.name);
                if(Files.exists(backup,NOFOLLOW_LINKS)){
                    if(info(backup).size()!=a.size||(Files.exists(local,NOFOLLOW_LINKS)&&!sd.marker(local,a)))
                        throw new IOException("Client recovery conflict. Both files have been kept.");
                    Files.move(backup,local,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                    sync(local.getParent());
                }else if(!Files.isRegularFile(local,NOFOLLOW_LINKS)||sd.marker(local,a)){
                    throw new IOException("Incomplete client recovery. Keep retained files.");
                }
            }
            Files.deleteIfExists(dir.resolve(".next"));
            if(Files.isDirectory(dir,NOFOLLOW_LINKS))sync(dir);
            Files.delete(sd.game.resolve(INDEX));sync(sd.game);
            Files.deleteIfExists(dir);
        }
        Files.delete(pending);sync(pending.getParent());
    }
    void relink(Path card)throws IOException {
        checkRoot(card);
        for(Asset a:assets.values())verify(safe(card,a.name),a);
        Files.deleteIfExists(record(".tested"));
        remember(card);
    }
    boolean retainedExists()throws IOException {
        return Files.isDirectory(retained(),NOFOLLOW_LINKS);
    }
    void release()throws IOException {
        if(!Files.isRegularFile(record(".tested"),NOFOLLOW_LINKS))
            throw new IOException("Play from this card first, then exit the game and confirm.");
        Path card=location();
        for(Asset a:assets.values()){
            verify(safe(card,a.name),a);
            info(safe(game,a.name));
            Path held=original(a);
            if(Files.exists(held,NOFOLLOW_LINKS))verify(held,a);
        }
        for(Asset a:assets.values())Files.deleteIfExists(original(a));
        Files.deleteIfExists(retained());
        try{Files.delete(retained().getParent());}catch(DirectoryNotEmptyException keep){}
    }
    void internal()throws IOException {
        long needed=FREE_RESERVE;
        for(Asset a:assets.values())if(marker(safe(game,a.name),a)&&!Files.exists(original(a),NOFOLLOW_LINKS))needed+=a.size;
        if(work.toFile().getUsableSpace()<needed)throw new IOException("Free internal storage to copy back the linked files.");
        Path card=null;
        for(Asset a:assets.values()){
            Path target=safe(game,a.name),held=original(a);
            if(!marker(target,a))continue;
            if(Files.exists(held,NOFOLLOW_LINKS)){
                verify(held,a);
                Files.move(held,target,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                sync(target.getParent());
            }else{
                if(card==null)card=location();
                Path temp=target.resolveSibling(".trasc-import-"+UUID.randomUUID());
                try{
                    if(!stream(safe(card,a.name),temp,a.size).equals(a.hash))throw new IOException("External asset changed. Relink first.");
                    verify(temp,a);
                    try(java.nio.channels.FileChannel f=java.nio.channels.FileChannel.open(temp,WRITE)){f.force(true);}
                    Files.move(temp,target,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                    sync(target.getParent());
                }finally{Files.deleteIfExists(temp);}
            }
        }
        Files.delete(game.resolve(INDEX));sync(game);
        // Older checkpoints may still require this grant. Never delete the card folder.
        if(retainedExists()){
            try{Files.delete(retained());}catch(DirectoryNotEmptyException keep){}
        }
    }
    // Verify all hashes at link, relink, update, restore and reclaim. Play
    // checks every file's size and time, rehashing when that snapshot changes.
    static final class View {
        int count;
        long size;
        String sample,sha;
        long sampleSize;
        final StringBuilder rows=new StringBuilder();
    }
    View validate(Path privateRoot,boolean full,Path launchTable)throws IOException {
        Path card=location();
        MessageDigest stats=StorageFiles.digest();
        View view=new View();
        Path canonical=privateRoot.toRealPath();
        for(Asset a:assets.values()){
            Path local=safe(privateRoot,a.name);
            if(!marker(local,a))continue;
            Path ext=safe(card,a.name);
            BasicFileAttributes s=info(ext);
            if(s.size()!=a.size)throw new IOException("SD file changed. Relink the matching game folder.");
            StorageFiles.hash(stats,a.name);
            StorageFiles.hash(stats,Long.toString(s.lastModifiedTime().toMillis()));
            if(view.count==0||a.size<view.sampleSize){
                view.sample=a.name;view.sha=a.hash;view.sampleSize=a.size;
            }
            if(launchTable!=null){
                view.rows.append(canonical.resolve(a.name)).append('\t').append(ext).append('\n');
                if(view.rows.length()>64*1024*1024)throw new IOException("Too many client paths to mount");
            }
            view.count++;view.size+=a.size;
        }
        byte[] current=stats.digest();
        Path snap=record(".stamp");
        if(full||!Files.isRegularFile(snap,NOFOLLOW_LINKS)||!Arrays.equals(current,small(snap,32))){
            for(Asset a:assets.values())if(marker(safe(privateRoot,a.name),a))verify(safe(card,a.name),a);
            replace(snap,current);
        }
        if(launchTable!=null&&view.count>0)
            replace(launchTable,("TRASC1 "+view.count+"\n"+view.rows).getBytes(StandardCharsets.UTF_8));
        return view;
    }
    void tested()throws IOException {replace(record(".tested"),new byte[]{1});}

    // A Custom install retains the unmodified program outside the client.
    // A fresh install needs it to verify the exact 1,440-slot variant. Never
    // follow a path from an imported receipt or export a directory of backups.
    private Path rof2Original()throws IOException {
        Path archive=safe(work,"backups/client-connection");
        if(!Files.isDirectory(archive,NOFOLLOW_LINKS))return null;
        try(DirectoryStream<Path> entries=Files.newDirectoryStream(archive)){
            for(Path dir:entries){
                if(!dir.getFileName().toString().matches("[0-9]{8}-[0-9]{6}-[0-9a-f]{12}")||!Files.isDirectory(dir,NOFOLLOW_LINKS))continue;
                Path saved=dir.resolve("original");
                if(!Files.isRegularFile(saved,NOFOLLOW_LINKS)||Files.size(saved)!=8774656L)continue;
                byte[] original=small(saved,8774656);
                if(ROF2_SHA.equals(hex(StorageFiles.digest().digest(original))))return saved;
                int pe=java.nio.ByteBuffer.wrap(original).order(java.nio.ByteOrder.LITTLE_ENDIAN).getInt(0x3c);
                if(pe<64||pe>original.length-24)continue;
                original[pe+22]^=0x20;
                if(ROF2_SHA.equals(hex(StorageFiles.digest().digest(original))))return saved;
            }
        }
        return null;
    }
    // Publish only after a second, independent read of every destination file.
    Path export(Path parent)throws IOException {
        checkRoot(parent);
        if(parent.startsWith(work)||work.startsWith(parent)||!Files.isWritable(parent))
            throw new IOException("Choose a writable game storage folder outside TRASC.");
        InitialClient plan=InitialClient.disk(profile,game,true);
        Path card=assets.isEmpty()?null:location();
        if(card!=null&&parent.startsWith(card))throw new IOException("Choose a destination outside the linked client.");
        long needed=plan.bytes;
        Map<String,Path> sources=new TreeMap<>();
        for(String name:plan.entries().keySet()){
            Path src=safe(game,name);
            Asset a=assets.get(name);
            if(a!=null&&marker(src,a)){
                needed+=a.size-info(src).size();src=safe(card,name);
            }
            sources.put(name,src);
        }
        if(profile.equals("custom")&&sources.keySet().stream().noneMatch(BASE::equalsIgnoreCase)
                &&plan.entries().entrySet().stream().anyMatch(e->e.getKey().equalsIgnoreCase("eqgame.exe")&&e.getValue().size==8775168)){
            Path original=rof2Original();
            if(original!=null){sources.put(BASE,original);needed+=Files.size(original);}
        }
        if(parent.toFile().getUsableSpace()<needed+FREE_RESERVE)throw new IOException("Not enough space for the exported game folder.");
        String key="TRASC-"+profile+"-"+UUID.randomUUID().toString().substring(0,8);
        Path dest=parent.resolve(key),part=parent.resolve(key+".partial");
        Files.createDirectory(part);
        try{
            for(Map.Entry<String,Path> item:sources.entrySet()){
                String name=item.getKey();Path src=item.getValue(),target=safe(part,name);
                Files.createDirectories(target.getParent());
                long length=info(src).size();
                String hash=stream(src,target,length);
                if(card!=null&&src.startsWith(card)&&!hash.equals(assets.get(name).hash))
                    throw new IOException("Linked asset changed. Relink before exporting.");
                try(java.nio.channels.FileChannel f=java.nio.channels.FileChannel.open(target,WRITE)){f.force(true);}
                if(!stream(target,null,length).equals(hash))throw new IOException("SD verification failed for "+name);
            }
            if(!InitialClient.disk(profile,game,true).stamp().equals(plan.stamp()))
                throw new IOException("Client changed during export. Retry after closing the game.");
            InitialClient check=InitialClient.disk(profile,part,false);
            if(check.bytes!=needed||!check.entries().keySet().equals(sources.keySet()))
                throw new IOException("Incomplete client export");
            Files.move(part,dest);
            return dest;
        }catch(IOException|RuntimeException ex){
            // Never recurse into shared storage to clean up paths after ejection.
            throw new IOException("Export incomplete. Internal files are safe. Check "+part.getFileName()+". "+ex.getMessage(),ex);
        }
    }
}
