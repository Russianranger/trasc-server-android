package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.*;

/** Read-only categorization and recent-write evidence; independent of server runtime health. */
final class LogCatalog {
    static final long ACTIVE_WINDOW_MS = 10000;

    static String category(String name) {
        String n = name.toLowerCase(Locale.ROOT);
        if (n.startsWith("server/")) return "server";
        if (n.startsWith("client/")) return "client";
        if (n.startsWith("build/") || n.startsWith("builds/") ||
                n.matches("(?:server-build|client-build|client-compiler|client-toolchain|compiler|cmake|ninja)(?:[-_.].*)?")) return "build";
        if (n.startsWith("client-") || n.startsWith("eqgame") || n.startsWith("eqw-") ||
                n.startsWith("traditional-camera-") || n.matches("(?:wine|dxvk|dinput8|d3d8|d3d9|turnip|virgl)(?:[-_.].*)?")) return "client";
        if (n.matches("(?:world|zone|login|loginserver|eqlaunch|ucs|queryserv|query_server|shared_memory|mariadb|mysql)(?:[-_.].*)?")) return "server";
        if (n.matches("(?:app|control|operation|runtime|android-crash|android-exit)(?:[-_.].*)?")) return "launcher";
        return "misc";
    }

    static boolean history(String name) {
        return name.toLowerCase(Locale.ROOT).matches(".*(?:\\.previous(?:\\.[0-9]+)?\\.log|\\.overflow\\.log|\\.log\\.[0-9]+(?:\\.gz)?)");
    }

    static final class Entry {
        final String name, category;
        final long size, modified;
        final boolean active;
        Entry(String name, BasicFileAttributes attrs, boolean active) {
            this.name = name; this.category = category(name);
            this.size = attrs.size(); this.modified = attrs.lastModifiedTime().toMillis(); this.active = active;
        }
    }

    private static final class Sample {
        final BasicFileAttributes attrs;
        final long lastWrite;
        Sample(BasicFileAttributes attrs, long lastWrite) { this.attrs = attrs; this.lastWrite = lastWrite; }
    }

    private String workspace;
    private Map<String, Sample> previous = new HashMap<>();

    synchronized List<Entry> scan(File work, long now) throws IOException {
        String identity = work.getAbsolutePath();
        if (!identity.equals(workspace)) { previous.clear(); workspace = identity; }
        Map<String, Sample> next = new HashMap<>();
        List<Entry> result = new ArrayList<>();
        for (Map.Entry<String, Path> item : LocalLogs.inventory(work).entrySet()) {
            String name = item.getKey();
            try {
                Path path = LocalLogs.checked(work.toPath(), work.toPath().relativize(item.getValue()).toString());
                BasicFileAttributes attrs = Files.readAttributes(path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
                if (!attrs.isRegularFile()) continue;
                Sample old = previous.get(name);
                long written = old == null ? attrs.lastModifiedTime().toMillis() : old.lastWrite;
                // Size, high-resolution mtime and inode detect appends, rewrites and rotation.
                if (old != null && (attrs.size() != old.attrs.size() ||
                        !attrs.lastModifiedTime().equals(old.attrs.lastModifiedTime()) ||
                        !Objects.equals(attrs.fileKey(), old.attrs.fileKey()))) written = now;
                boolean active = attrs.size() > 0 && !history(name) && written <= now && now - written <= ACTIVE_WINDOW_MS;
                result.add(new Entry(name, attrs, active));
                next.put(name, new Sample(attrs, written));
            } catch (NoSuchFileException rotated) { /* Rotation between inventory and stat. */ }
        }
        previous = next;
        result.sort(Comparator.comparingLong((Entry entry) -> entry.modified).reversed().thenComparing(entry -> entry.name));
        return result;
    }
}
