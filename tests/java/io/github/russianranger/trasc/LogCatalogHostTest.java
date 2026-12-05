package io.github.russianranger.trasc;

import java.nio.file.*;
import java.nio.file.attribute.FileTime;
import java.util.*;

public final class LogCatalogHostTest {
    static void check(boolean value,String message) { if(!value)throw new AssertionError(message); }
    static LogCatalog.Entry find(List<LogCatalog.Entry> entries,String name) {
        return entries.stream().filter(e->e.name.equals(name)).findFirst().orElseThrow();
    }
    static void write(Path root,String name,String text,long time)throws Exception {
        Path file=root.resolve(name);Files.createDirectories(file.getParent());Files.writeString(file,text);Files.setLastModifiedTime(file,FileTime.fromMillis(time));
    }
    public static void main(String[] args)throws Exception {
        Path root=Files.createTempDirectory("trasc-log-catalog");
        try {
            long now=1700000000000L;
            LogCatalog catalog=new LogCatalog();
            for(String profile:new String[]{"custom","traditional","takp"}) {
                Path work=root.resolve(profile);
                Map<String,String> expected=new LinkedHashMap<>();
                expected.put("world.log","server");expected.put("mariadb.previous.2.log","server");
                expected.put("server/zone/gfaydark_version_0_inst_id_0_port_7000_42.log","server");
                expected.put("client-wine.log","client");expected.put("client/Logs/dbg.txt","client");
                expected.put("eqgame_d3d9.log","client");expected.put("traditional-camera-recovery.log","client");
                expected.put("server-build.log","build");expected.put("server-build.previous.log","build");
                expected.put("client-compiler.log","build");expected.put("client-compiler-display.previous.3.log","build");
                expected.put("control.log","launcher");expected.put("runtime.log","launcher");expected.put("android-exit.log","launcher");
                expected.put("unknown-diagnostic.txt","misc");
                for(String name:expected.keySet()) {
                    String relative=name.startsWith("server/")?"server/logs/"+name.substring(7):name.startsWith("client/")?"client/current/"+name.substring(7):"logs/"+name;
                    write(work,relative,"initial",now-100000);
                }
                List<LogCatalog.Entry> entries=catalog.scan(work.toFile(),now);
                for(var item:expected.entrySet())check(find(entries,item.getKey()).category.equals(item.getValue()),profile+" category: "+item.getKey());
                check(entries.stream().noneMatch(e->e.active),"Old imports must be quiet");
                // Observe a real append even when a producer preserves its timestamp.
                write(work,"logs/world.log","initial plus new output",now-100000);
                check(find(catalog.scan(work.toFile(),now+1000),"world.log").active,"Append becomes active");
                check(!find(catalog.scan(work.toFile(),now+12000),"world.log").active,"Quiet file leaves Active");
                write(work,"logs/client-wine.log","same-size rewrite",now+13000);
                check(find(catalog.scan(work.toFile(),now+13000),"client-wine.log").active,"Rewrite becomes active");
                write(work,"logs/server-build.previous.log","recent archived build",now+13000);
                check(!find(catalog.scan(work.toFile(),now+13000),"server-build.previous.log").active,"Rotated history is not active");
                write(work,"logs/server-build.log","",now+14000);
                check(!find(catalog.scan(work.toFile(),now+14000),"server-build.log").active,"Cleared log is not active");
                Files.move(work.resolve("logs/world.log"),work.resolve("logs/world.previous.log"));
                write(work,"logs/world.log","fresh process",now+15000);
                check(find(catalog.scan(work.toFile(),now+15000),"world.log").active,"Rotation tracks the new current file");
                Files.delete(work.resolve("logs/world.log"));
                check(catalog.scan(work.toFile(),now+16000).stream().noneMatch(e->e.name.equals("world.log")),"Deleted log leaves catalog");
            }
            Path empty=root.resolve("empty");Files.createDirectories(empty);
            check(catalog.scan(empty.toFile(),now).isEmpty(),"Profile switching never leaks previous entries");
            Path outside=root.resolve("outside.txt");Files.writeString(outside,"private");Files.createDirectories(empty.resolve("logs"));
            Files.createSymbolicLink(empty.resolve("logs/escape.log"),outside);
            check(catalog.scan(empty.toFile(),now).isEmpty(),"Catalog excludes links");
            write(empty,"logs/new.log","new",now);write(empty,"logs/future.log","future",now+60000);
            entriesCheck(new LogCatalog().scan(empty.toFile(),now));
            System.out.println("PASS: categorized logs, write activity/expiry, rotation, clearing, profile isolation and symlink exclusion");
        } finally {
            try(var paths=Files.walk(root)){for(Path path:paths.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(path);}
        }
    }
    static void entriesCheck(List<LogCatalog.Entry> entries) {
        check(find(entries,"new.log").active,"First scan recognizes a recent write");
        check(!find(entries,"future.log").active,"Future timestamps cannot stay active indefinitely");
    }
}
