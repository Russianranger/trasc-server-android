package io.github.russianranger.trasc;

import java.io.IOException;
import java.net.URI;
import java.net.URISyntaxException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Properties;
import java.util.Set;

/** The same declaration rules apply to a template, the local registry, and restored backups. */
final class WorldRequirements {
    static final int MAX_FILES = 32, MAX_BUILDS = 16;
    static final int MAX_REGISTRY_BYTES = 1024 * 1024;
    private static final List<String> FILE_FIELDS = Arrays.asList("id", "kind", "label", "filename", "sha256", "url", "target", "stripRoot");
    private static final List<String> BUILD_FIELDS = Arrays.asList("label", "sha256");
    private static final String SEGMENT = "[A-Za-z0-9][A-Za-z0-9_.-]{0,79}";

    final List<Map<String,String>> files;
    final List<Map<String,String>> clientBuilds;

    WorldRequirements(String family, List<Map<String,String>> files, List<Map<String,String>> builds) throws IOException {
        if (files.size() > MAX_FILES || builds.size() > MAX_BUILDS) throw new IOException("Too many template requirements");
        this.files = checkedRows(files, FILE_FIELDS);
        this.clientBuilds = checkedRows(builds, BUILD_FIELDS);
        Set<String> ids = new HashSet<>(), targets = new HashSet<>(), digests = new HashSet<>(), contentKinds = new HashSet<>();
        for (Map<String,String> file : this.files) {
            String id = file.getOrDefault("id", ""), kind = file.getOrDefault("kind", "");
            if (!id.matches("[a-z][a-z0-9_-]{0,47}") || !ids.add(id))
                throw new IOException("Each required file needs a unique lowercase ID");
            if (!Arrays.asList("dependency","database","quests","maps","assets").contains(kind))
                throw new IOException("Unknown template file kind for " + id);
            if ("takp".equals(family) && !Arrays.asList("quests","maps").contains(kind))
                throw new IOException("TAKP supports external quests and maps");
            if ("custom".equals(family) && "assets".equals(kind)) throw new IOException("Triptych uses the support assets in its server source");
            if (!kind.equals("dependency") && !contentKinds.add(kind)) throw new IOException("Only one template file can install " + kind);
            String filename = file.getOrDefault("filename", "");
            if (!filename.matches("[A-Za-z0-9][A-Za-z0-9_. -]{0,159}") || filename.endsWith(".") || filename.endsWith(" ")
                    || filename.matches("(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])([.].*)?"))
                throw new IOException("Choose a portable filename for " + id);
            String lower = filename.toLowerCase(Locale.ROOT);
            if ("database".equals(kind) && !(lower.endsWith(".sql") || lower.endsWith(".sql.gz") || lower.endsWith(".zip")))
                throw new IOException("A database requirement must use SQL, compressed SQL or ZIP");
            if (Arrays.asList("quests","maps","assets").contains(kind) && !lower.matches(".*[.](zip|tar|tar[.](gz|bz2|xz)|tgz|tbz2|txz)"))
                throw new IOException("A content requirement must use a supported ZIP or TAR archive");
            if (file.containsKey("url")) validateUrl(file.get("url"));
            if ("dependency".equals(kind)) {
                if (!filename.toLowerCase(Locale.ROOT).endsWith(".zip")) throw new IOException("A build dependency must use a ZIP archive");
                String target = file.getOrDefault("target", "");
                if (target.length() > 240 || !target.matches("(libs|submodules)(/" + SEGMENT + ")+"))
                    throw new IOException("Choose a source directory below libs/ or submodules/ for " + id);
                if ("traditional".equals(family) && target.matches("submodules/(websocketpp|vcpkg)(/.*)?"))
                    throw new IOException("Traditional manages this dependency destination: " + target);
                for (String other : targets)
                    if (target.equals(other) || target.startsWith(other + "/") || other.startsWith(target + "/"))
                        throw new IOException("Template dependency destinations overlap");
                targets.add(target);
                if (file.containsKey("stripRoot") && !file.get("stripRoot").matches(SEGMENT))
                    throw new IOException("Choose one ZIP wrapper directory for " + id);
            } else if (file.containsKey("target") || file.containsKey("stripRoot")) {
                throw new IOException("Only a build dependency may declare a source destination");
            }
        }
        for (Map<String,String> build : this.clientBuilds)
            if (!digests.add(build.get("sha256"))) throw new IOException("Duplicate supported client build");
    }

    private static List<Map<String,String>> checkedRows(List<Map<String,String>> entries,List<String> fields) throws IOException {
        List<Map<String,String>> result = new ArrayList<>();
        for (Map<String,String> entry : entries) {
            if (!fields.containsAll(entry.keySet()) || entry.containsValue(null)) throw new IOException("Unknown or invalid template requirement field");
            String label = entry.getOrDefault("label", "");
            if (label.isEmpty() || whitespace(label.codePointAt(0)) || whitespace(label.codePointBefore(label.length())) || label.codePointCount(0,label.length()) > 80
                    || label.codePoints().anyMatch(c -> Character.isISOControl(c) || Character.getType(c)==Character.FORMAT
                            || Character.getType(c)==Character.SURROGATE || c==0x2028 || c==0x2029))
                throw new IOException("Choose a single-line requirement label of 1 to 80 characters");
            if (!entry.getOrDefault("sha256", "").matches("[a-f0-9]{64}"))
                throw new IOException("Supply a lowercase SHA-256 digest for " + label);
            result.add(Collections.unmodifiableMap(new LinkedHashMap<>(entry)));
        }
        return Collections.unmodifiableList(result);
    }

    private static boolean whitespace(int codepoint) {
        return Character.isWhitespace(codepoint) || Character.isSpaceChar(codepoint);
    }

    // Avoid DNS/network I/O when previewing a template. The download handler also checks resolved addresses.
    private static void validateUrl(String url) throws IOException {
        URI uri;
        try { uri = new URI(url); }
        catch (URISyntaxException e) { throw new IOException("Invalid template download URL", e); }
        String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
        if (url.length() > 2048 || !url.equals(uri.toASCIIString()) || !"https".equals(uri.getScheme())
                || uri.getRawUserInfo() != null || uri.getRawFragment() != null
                || host.length() > 253 || !host.matches("([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?[.])+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
                || host.endsWith(".localhost") || host.endsWith(".internal") || host.endsWith(".local") || host.endsWith(".home.arpa")
                || "home.arpa".equals(host) || (uri.getPort() != -1 && uri.getPort() != 443))
            throw new IOException("Choose a public HTTPS download URL without credentials or a fragment");
    }

    void write(Properties values, String slot) {
        String prefix = slot + ".requirements.";
        values.setProperty(prefix + "version", "2");
        writeRows(values, prefix + "file.", files);
        writeRows(values, prefix + "build.", clientBuilds);
    }

    private static void writeRows(Properties values, String prefix, List<Map<String,String>> rows) {
        for (int i=0; i<rows.size(); i++)
            for (Map.Entry<String,String> e : rows.get(i).entrySet())
                values.setProperty(prefix+i+"."+e.getKey(), e.getValue());
    }

    static WorldRequirements read(Properties values, String slot, String family) throws IOException {
        String prefix = slot + ".requirements.";
        List<Map<String,String>> files = new ArrayList<>(), builds = new ArrayList<>();
        boolean present = false;
        for (String key : values.stringPropertyNames()) {
            if (!key.startsWith(prefix)) continue;
            present = true;
            String suffix = key.substring(prefix.length());
            if (suffix.equals("version")) continue;
            String[] path = suffix.split("[.]", -1);
            if (path.length != 3 || !path[1].matches("0|[1-9][0-9]?")) throw new IOException("Invalid saved template field");
            boolean file = path[0].equals("file");
            if (!file && !path[0].equals("build")) throw new IOException("Invalid saved template requirement");
            int index = Integer.parseInt(path[1]);
            if (index >= (file ? MAX_FILES : MAX_BUILDS)) throw new IOException("Too many saved requirements");
            List<Map<String,String>> rows = file ? files : builds;
            while (rows.size() <= index) rows.add(new LinkedHashMap<>());
            rows.get(index).put(path[2],values.getProperty(key));
        }
        if (!present) return null;
        if (!"2".equals(values.getProperty(prefix+"version"))) throw new IOException("Unknown saved template version");
        return new WorldRequirements(family, files, builds);
    }
}
