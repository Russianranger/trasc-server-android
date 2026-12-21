package io.github.russianranger.trasc;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;

/** Single Profile Backups stream (trasc-session-3) like All Profile Backups: no per-file ZIP index, no 200,000-entry cap. */
public final class SingleStreamSessionHostTest {
    interface Operation {void run()throws Exception;}
    static void check(boolean condition,String message){if(!condition)throw new AssertionError(message);}
    static String rejected(Operation action,String message)throws Exception {
        try{action.run();}catch(IOException expected){return String.valueOf(expected.getMessage());}
        throw new AssertionError("Accepted "+message);
    }
    static Path write(Path root,String relative,String data)throws IOException {
        Path p=root.resolve(relative);Files.createDirectories(p.getParent());Files.write(p,data.getBytes(StandardCharsets.UTF_8));return p;
    }
    static int members(File archive)throws IOException {try(ZipFile zip=new ZipFile(archive)){return zip.size();}}

    /** A world home with rootfs and work side by side, including every component whose restore parent is nested. */
    static Path world(Path tmp,String name)throws IOException {
        Path home=tmp.resolve(name),rootfs=home.resolve("rootfs"),work=home.resolve("work");
        write(rootfs,"etc/trasc-runtime.json","{\"profile\":\"custom\"}");Files.createSymbolicLink(rootfs.resolve("bin"),Paths.get("usr/bin"));
        write(rootfs,"var/lib/dpkg/info/binutils-common:arm64.conffiles","/etc/test.conf\n");
        write(work,"settings.json","{\"profile\":\"custom\"}");SessionArchive.chmod(work.resolve("settings.json"),0600);
        write(work,"database/peq/account.ibd","accounts");
        write(work,"server/bin/world","binary");SessionArchive.chmod(work.resolve("server/bin/world"),0755);
        write(work,"server/bin.previous/world","previous");write(work,"server/logs/zone.log","server log");write(work,"server/quests/a.pl","quest");
        write(work,"logs/control.log","app log");write(work,"maps/base/a.map","map");write(work,"sources/current/README","source");
        write(work,"incoming/.template-database/seed.sql","seed");
        write(work,"builds/current-4b2328626dc4/CMakeCache.txt","cache");write(work,"backups/database-20261215-000000-ab12.sql.gz","snapshot");
        write(work,"client/current/eqgame.exe","client");Files.createDirectories(work.resolve("client/prefix/dosdevices"));
        Files.createSymbolicLink(work.resolve("client/prefix/dosdevices/d:"),Paths.get("/client"));
        Files.createSymbolicLink(work.resolve("server/maps"),Paths.get("/work/maps"));
        Files.createSymbolicLink(work.resolve("client/broken"),Paths.get("missing-target"));
        write(work,"client/readonly/keep","readonly");SessionArchive.chmod(work.resolve("client/readonly"),0555);
        // Excluded exactly as format 1 excludes them.
        write(work,"run/api-token","secret");write(work,"exports/old.zip","old export");write(work,"incoming/skip.zip","temporary");
        write(home,"world-profile.properties","active=custom\n");
        return home;
    }
    static void verify(Path stage,String label)throws IOException {
        check(Files.readString(stage.resolve("rootfs/etc/trasc-runtime.json")).contains("custom"),label+"runtime marker");
        check(Files.readSymbolicLink(stage.resolve("rootfs/bin")).toString().equals("usr/bin"),label+"runtime link");
        check(Files.readString(stage.resolve("rootfs/var/lib/dpkg/info/binutils-common:arm64.conffiles")).equals("/etc/test.conf\n"),label+"Debian multiarch name");
        check(SessionArchive.mode(stage.resolve("work/settings.json"))==0600,label+"credential mode");
        check(Files.readString(stage.resolve("work/database/peq/account.ibd")).equals("accounts"),label+"database");
        check(SessionArchive.mode(stage.resolve("work/server/bin/world"))==0755&&Files.readString(stage.resolve("work/server/bin.previous/world")).equals("previous"),label+"binaries inside server/");
        check(Files.readString(stage.resolve("work/server/logs/zone.log")).equals("server log")&&Files.readString(stage.resolve("work/server/quests/a.pl")).equals("quest"),label+"server logs and quests");
        check(Files.readString(stage.resolve("work/incoming/.template-database/seed.sql")).equals("seed"),label+"template database under the synthetic incoming/");
        check(Files.readString(stage.resolve("work/builds/current-4b2328626dc4/CMakeCache.txt")).equals("cache"),label+"compiler cache");
        check(Files.readSymbolicLink(stage.resolve("work/client/prefix/dosdevices/d:")).toString().equals("/client"),label+"Wine drive link");
        check(Files.readSymbolicLink(stage.resolve("work/server/maps")).toString().equals("/work/maps"),label+"guest server link");
        check(Files.isSymbolicLink(stage.resolve("work/client/broken")),label+"broken link stays a link");
        check(SessionArchive.mode(stage.resolve("work/client/readonly"))==0555,label+"read-only directory mode");
        check(!Files.exists(stage.resolve("work/run/api-token"))&&!Files.exists(stage.resolve("work/exports/old.zip"))&&!Files.exists(stage.resolve("work/incoming/skip.zip")),label+"exclusions");
        for(String dir:new String[]{"run","incoming","exports"})check(Files.isDirectory(stage.resolve("work/"+dir),LinkOption.NOFOLLOW_LINKS),label+"fresh "+dir+"/");
    }
    /** Path → type, mode, link target or content hash, for comparing two staged trees. */
    static Map<String,String> tree(Path root)throws Exception {
        Map<String,String> result=new TreeMap<>();MessageDigest sha=MessageDigest.getInstance("SHA-256");
        try(java.util.stream.Stream<Path> all=Files.walk(root)) {
            for(Path p:(Iterable<Path>)all::iterator) {
                String name=root.relativize(p).toString();
                if(Files.isSymbolicLink(p))result.put(name,"L "+Files.readSymbolicLink(p));
                else if(Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS))result.put(name,"D "+Integer.toOctalString(SessionArchive.mode(p)));
                else result.put(name,"F "+Integer.toOctalString(SessionArchive.mode(p))+" "+SessionArchive.hex(sha.digest(Files.readAllBytes(p))));
            }
        }
        return result;
    }
    static void noJournals(Path folder,String label)throws IOException {
        try(java.util.stream.Stream<Path> files=Files.list(folder)){check(files.noneMatch(p->p.getFileName().toString().startsWith("session-finalize-")),label+": finalization journals removed");}
    }

    static void basic(Path tmp)throws Exception {
        Path home=world(tmp,"world");File rootfs=home.resolve("rootfs").toFile(),work=home.resolve("work").toFile();
        File archive=tmp.resolve("single.zip").toFile();
        SessionArchive.create(rootfs,work,archive,"test","custom",new Properties(),s->{});
        Properties m=SessionArchive.readManifest(archive);
        check(StreamSessionArchive.SINGLE_FORMAT.equals(m.getProperty("format"))&&"custom".equals(m.getProperty("profile")),"Single Profile Backup writes trasc-session-3");
        check(members(archive)==2,"Two ZIP members: no per-file ZIP index");
        check(!SessionArchive.allProfiles(m),"A single-profile stream never routes to All Profile Restore");
        SessionArchive.requireProfile(archive,"custom");
        check(rejected(()->SessionArchive.requireProfile(archive,"traditional"),"another world's restore").contains("different world profile"),"Other worlds refuse it");
        SessionArchive.RestorePlan plan=new SessionArchive.RestorePlan(m,new WorldProfiles(home.toFile()));
        check(!plan.all&&plan.selected.equals("custom"),"Single Profile Restore review accepts the streaming format");
        Path stage=tmp.resolve("stage");SessionArchive.restore(archive,stage.toFile(),s->{});verify(stage,"stream: ");noJournals(tmp,"stream restore");

        // The format-1 reader stays: an existing trasc-session-1 ZIP restores to the identical staged tree.
        File legacy=tmp.resolve("legacy.zip").toFile();SessionArchive.createLegacy(rootfs,work,legacy,"test","custom",new Properties(),s->{});
        Properties lm=SessionArchive.readManifest(legacy);
        check("trasc-session-1".equals(lm.getProperty("format"))&&members(legacy)>2,"Legacy fixture is a per-file format-1 ZIP");
        check(!new SessionArchive.RestorePlan(lm,new WorldProfiles(home.toFile())).all,"Format-1 single backups are still reviewed for restore");
        Path legacyStage=tmp.resolve("legacy-stage");SessionArchive.restore(legacy,legacyStage.toFile(),s->{});verify(legacyStage,"legacy: ");
        check(tree(stage).equals(tree(legacyStage)),"Streaming and format-1 restores stage identical trees");

        // Direct destination: the ZIP goes to the caller's stream and no private copy is written.
        File spool=tmp.resolve("spool/never-created.zip").toFile(),destination=tmp.resolve("destination.zip").toFile();
        try(OutputStream out=new FileOutputStream(destination)){SessionArchive.create(rootfs,work,spool,"test","custom",new Properties(),s->{},out);}
        check(!spool.exists(),"Direct-destination export writes no private ZIP");
        check(StreamSessionArchive.SINGLE_FORMAT.equals(SessionArchive.readManifest(destination).getProperty("format"))&&members(destination)==2,"Destination holds the streaming archive");
        Path direct=tmp.resolve("direct-stage");SessionArchive.restore(destination,direct.toFile(),s->{});check(tree(direct).equals(tree(stage)),"Streamed destination restores the same tree");

        // Cancel and provider failures leave nothing behind.
        boolean[] copying={false};int[] calls={0};
        SessionArchive.Progress cancel=new SessionArchive.Progress(){public void update(String s){}public void bytes(long n,long total){copying[0]=true;}public void check()throws IOException {if(copying[0]&&++calls[0]>3)throw new InterruptedIOException("cancelled");}};
        File cancelled=tmp.resolve("cancelled.zip").toFile();
        rejected(()->SessionArchive.create(rootfs,work,cancelled,"test","custom",new Properties(),cancel),"cancelled backup");check(!cancelled.exists(),"Cancelled local backup is removed");
        OutputStream broken=new OutputStream(){int count;public void write(int b)throws IOException{if(++count>32)throw new IOException("provider full");}};
        File notCreated=tmp.resolve("not-created.zip").toFile();
        check(rejected(()->SessionArchive.create(rootfs,work,notCreated,"test","custom",new Properties(),s->{},broken),"provider failure").contains("provider full"),"Destination write failures surface");
        check(!notCreated.exists(),"Provider failure writes no private ZIP");
        check(rejected(()->SessionArchive.create(tmp.resolve("missing-rootfs").toFile(),work,tmp.resolve("x.zip").toFile(),"test","custom",new Properties(),s->{}),"backup without a runtime").contains("Install the runtime"),"A world without a runtime cannot be backed up");

        // Corruption and ZIP-level tampering are refused before activation.
        byte[] original=Files.readAllBytes(archive.toPath());
        File injected=tmp.resolve("injected.zip").toFile();
        try(ZipFile in=new ZipFile(archive);ZipOutputStream out=new ZipOutputStream(new FileOutputStream(injected))) {
            for(ZipEntry e:Collections.list(in.entries())){out.putNextEntry(new ZipEntry(e.getName()));try(InputStream data=in.getInputStream(e)){data.transferTo(out);}out.closeEntry();}
            out.putNextEntry(new ZipEntry("database/peq/account.ibd"));out.write("replacement".getBytes(StandardCharsets.UTF_8));out.closeEntry();
        }
        check(rejected(()->SessionArchive.restore(injected,tmp.resolve("injected-stage").toFile(),s->{}),"an extra ZIP member").contains("streaming ZIP member"),"Extra ZIP members are refused");
        File corrupt=tmp.resolve("corrupt.zip").toFile();
        try(ZipFile in=new ZipFile(archive);ZipOutputStream out=new ZipOutputStream(new FileOutputStream(corrupt))) {
            for(ZipEntry e:Collections.list(in.entries())) {
                byte[] data;try(InputStream stream=in.getInputStream(e)){data=stream.readAllBytes();}
                if(e.getName().equals(StreamSessionArchive.PAYLOAD)){String text=new String(data,StandardCharsets.ISO_8859_1);int at=text.indexOf("accounts");check(at>0,"Fixture payload located");data[at]^=1;}
                out.putNextEntry(new ZipEntry(e.getName()));out.write(data);out.closeEntry();
            }
        }
        check(rejected(()->SessionArchive.restore(corrupt,tmp.resolve("corrupt-stage").toFile(),s->{}),"a corrupted file").contains("checksum"),"Corrupted file content fails its checksum");
        check(Arrays.equals(original,Files.readAllBytes(archive.toPath())),"Fixture archive unchanged");
        noJournals(tmp,"refused restores");
        System.out.println("Single streaming: roundtrip, legacy parity, direct destination, cancel/provider cleanup and tamper refusal passed");
    }

    static StreamSessionArchive.Record rec(char type,String name,String link){return new StreamSessionArchive.Record(type,type=='L'?0:0755,0,name,link);}
    static File crafted(Path tmp,String name,List<StreamSessionArchive.Record> records,String format)throws Exception {
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();DataOutputStream out=new DataOutputStream(bytes);out.writeInt(StreamSessionArchive.MAGIC);
        StreamSessionArchive.Totals totals=new StreamSessionArchive.Totals();
        for(StreamSessionArchive.Record r:records){totals.add(r);StreamSessionArchive.header(out,r);if(r.type=='F')out.write(SessionArchive.sha().digest());}
        out.writeByte(0);out.flush();byte[] data=bytes.toByteArray();
        Properties m=new Properties();m.setProperty("format",format);m.setProperty("profile","custom");m.setProperty("architecture","arm64");m.setProperty("database_state","clean_shutdown");
        m.setProperty("entries",""+totals.count);m.setProperty("uncompressed_bytes","0");m.setProperty("metadata_bytes",""+totals.metadata);m.setProperty("payload_sha256",SessionArchive.hex(SessionArchive.sha().digest(data)));
        File f=tmp.resolve(name+".zip").toFile();
        try(ZipOutputStream zip=new ZipOutputStream(new FileOutputStream(f))) {
            zip.putNextEntry(new ZipEntry(StreamSessionArchive.PAYLOAD));zip.write(data);zip.closeEntry();
            zip.putNextEntry(new ZipEntry(SessionArchive.MANIFEST));m.store(zip,"");zip.closeEntry();
        }
        return f;
    }
    static void attacks(Path tmp)throws Exception {
        String single=StreamSessionArchive.SINGLE_FORMAT;
        List<StreamSessionArchive.Record> valid=Arrays.asList(rec('D',"runtime",""),rec('D',"runtime/etc",""),rec('F',"runtime/etc/trasc-runtime.json",""),rec('F',"configuration/settings.json",""));
        Map<String,List<StreamSessionArchive.Record>> cases=new LinkedHashMap<>();
        cases.put("all-profile names in a single archive",Arrays.asList(rec('D',"worlds/custom/client","")));
        cases.put("global preferences in a single archive",Arrays.asList(rec('F',"global/preferences.properties","")));
        cases.put("unknown component",Arrays.asList(rec('D',"evil","")));
        cases.put("duplicate file",Arrays.asList(rec('D',"client",""),rec('F',"client/a",""),rec('F',"client/a","")));
        cases.put("child under a link",Arrays.asList(rec('L',"client","/tmp"),rec('F',"client/escape","")));
        cases.put("path traversal",Arrays.asList(rec('D',"client",""),rec('F',"client/../../escape","")));
        cases.put("server/bin alias of the binaries component",Arrays.asList(rec('D',"server",""),rec('F',"server/bin/alias","")));
        cases.put("runtime root as a file",Arrays.asList(rec('F',"runtime","")));
        cases.put("settings as a link",Arrays.asList(rec('L',"configuration/settings.json","/etc/passwd")));
        cases.put("missing runtime marker and settings",Arrays.asList(rec('D',"client","")));
        int i=0;
        for(Map.Entry<String,List<StreamSessionArchive.Record>> c:cases.entrySet()) {
            File archive=crafted(tmp,"attack-"+i,c.getValue(),single);Path stage=tmp.resolve("attack-stage-"+i++);
            rejected(()->SessionArchive.restore(archive,stage.toFile(),s->{}),c.getKey());
        }
        check(!Files.exists(tmp.resolve("escape"))&&!Files.exists(tmp.getParent().resolve("escape")),"Traversal wrote nothing outside staging");
        File good=crafted(tmp,"minimal",valid,single);Path stage=tmp.resolve("minimal-stage");SessionArchive.restore(good,stage.toFile(),s->{});
        check(Files.isRegularFile(stage.resolve("rootfs/etc/trasc-runtime.json"))&&Files.isRegularFile(stage.resolve("work/settings.json")),"Minimal valid single stream restores");
        rejected(()->SessionArchive.restore(crafted(tmp,"relabelled",valid,StreamSessionArchive.FORMAT),tmp.resolve("relabelled-stage").toFile(),s->{}),"single records relabelled as an All Profile Backup");
        noJournals(tmp,"crafted restores");
        System.out.println("Single streaming: "+(cases.size()+1)+" crafted streams refused");
    }

    /** Above the old 200,000-entry cap: the format-1 writer refuses, the streaming writer round-trips at a 48 MiB heap. */
    static void large(Path tmp)throws Exception {
        Path home=tmp.resolve("large"),rootfs=home.resolve("rootfs"),work=home.resolve("work");
        write(rootfs,"etc/trasc-runtime.json","{}");write(work,"settings.json","{}");write(work,"database/world.ibd","world");
        int files=200001;Path tree=work.resolve("client/current/files");
        for(int i=0;i<files;i++){Path dir=tree.resolve(""+(i/1000));if(i%1000==0)Files.createDirectories(dir);Files.createFile(dir.resolve(""+i));}
        rejected(()->SessionArchive.createLegacy(rootfs.toFile(),work.toFile(),tmp.resolve("legacy-large.zip").toFile(),"test","custom",new Properties(),s->{}),"format-1 backup above its entry cap");
        File archive=tmp.resolve("large.zip").toFile();SessionArchive.create(rootfs.toFile(),work.toFile(),archive,"test","custom",new Properties(),s->{});
        Properties m=SessionArchive.readManifest(archive);
        check(Integer.parseInt(m.getProperty("entries"))>SessionArchive.MAX_FILES&&members(archive)==2,"More than 200,000 entries in two ZIP members");
        Path stage=tmp.resolve("large-stage");SessionArchive.restore(archive,stage.toFile(),s->{});
        for(int n:new int[]{0,100000,files-1})check(Files.isRegularFile(stage.resolve("work/client/current/files/"+(n/1000)+"/"+n)),"Boundary file restored: "+n);
        try(java.util.stream.Stream<Path> all=Files.walk(stage.resolve("work/client/current/files"))){check(all.filter(p->Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)).count()==files,"Every file restored");}
        System.out.println("Single streaming: "+m.getProperty("entries")+"-entry world restored; the format-1 writer refused it");
    }

    public static void main(String[] args)throws Exception {
        Path tmp=Files.createTempDirectory("trasc-single-stream-");
        try {
            basic(tmp);attacks(tmp);
            if(args.length>0&&args[0].equals("--large"))large(tmp);
            System.out.println("PASS: single-profile streaming roundtrip, format-1 parity, direct destination, cleanup and refusals");
        } finally {SessionArchive.removeTree(tmp.toFile());}
    }
}
