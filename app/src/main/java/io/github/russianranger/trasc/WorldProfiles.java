package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.text.Normalizer;
import java.util.*;
import java.util.regex.Pattern;

/** Built-in worlds keep their original homes. Named worlds use stable slots independent of their display names. */
final class WorldProfiles {
    static final String REGISTRY_FILE = "world-profiles.properties";
    static final List<String> OPTIONAL_IDS = Collections.unmodifiableList(Arrays.asList("world1", "world2", "world3"));
    private static final List<String> BUILT_INS = Arrays.asList("custom", "traditional", "takp");
    private static final List<String> CLIENTS = Arrays.asList("rof2", "takp", "hailstone", "tob");
    private static final Pattern REPOSITORY = Pattern.compile(
            "https://github[.]com/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_.-]{1,100}");
    private static final Pattern REVISION = Pattern.compile("[A-Za-z0-9_][A-Za-z0-9._/+-]{0,199}");
    private static final Object REGISTRY_LOCK = new Object();

    final File base;
    private Properties definitions = new Properties();
    private final Map<String,WorldRequirements> requirementsCache = new HashMap<>();
    private volatile String current="custom";
    private int operations;
    private boolean switching;
    private boolean maintenance;
    private String error;
    WorldProfiles(File base) {
        this.base=base;
        try {reload();} catch(IOException e){error="Cannot read the selected world profile: "+e.getMessage();}
    }
    static String valid(String id)throws IOException {
        if(!BUILT_INS.contains(id)&&!OPTIONAL_IDS.contains(id))throw new IOException("Unknown world profile");
        return id;
    }
    static String read(File base)throws IOException {
        File file=new File(base,"world-profile.properties");
        if(Files.isSymbolicLink(file.toPath()))throw new IOException("Invalid profile selection");
        if(!file.exists())return "custom";
        if(file.length()>4096)throw new IOException("Invalid profile selection");
        Properties p = readProperties(file);
        return valid(p.getProperty("active"));
    }
    private static Properties readProperties(File file) throws IOException {
        if (Files.isSymbolicLink(file.toPath()) || !file.isFile() || file.length() > WorldRequirements.MAX_REGISTRY_BYTES)
            throw new IOException("Invalid world profile file");
        Properties properties = new Properties();
        try (InputStream in = new FileInputStream(file)) {
            properties.load(in);
        } catch (IllegalArgumentException malformed) {
            throw new IOException("Invalid world profile file", malformed);
        }
        return properties;
    }

    private Properties loadDefinitions() throws IOException {
        File file = new File(base, REGISTRY_FILE);
        Properties loaded = Files.exists(file.toPath(), LinkOption.NOFOLLOW_LINKS)
                ? readProperties(file) : new Properties();
        validateDefinitions(loaded);
        return loaded;
    }

    synchronized void reload() throws IOException {
        synchronized (REGISTRY_LOCK) {
            Properties loaded = loadDefinitions();
            String selected = read(base);
            if (OPTIONAL_IDS.contains(selected) && !loaded.containsKey(selected + ".name"))
                throw new IOException("Selected world has no profile definition");
            definitions = loaded;
            requirementsCache.clear();
            current = selected;
            error = null;
        }
    }

    String current() { return current; }

    static String label(String id) {
        if ("custom".equals(id)) return "TRASC Custom";
        if ("traditional".equals(id)) return "Traditional EQEmu";
        if ("takp".equals(id)) return "TAKP World";
        return OPTIONAL_IDS.contains(id) ? "World " + id.charAt(id.length()-1) : "Unknown world";
    }

    static boolean isAdditional(String id) { return OPTIONAL_IDS.contains(id); }
    synchronized String displayName(String id) { return definitions.getProperty(id + ".name", label(id)); }
    synchronized String family(String id) {
        String family = definitions.getProperty(id + ".family");
        if (family != null) return family;
        if (BUILT_INS.contains(id)) return id;
        throw new IllegalArgumentException("World has no registered server template");
    }
    String activeFamily() { return family(current()); }
    synchronized String clientKind(String id) {
        return definitions.getProperty(id + ".client", "takp".equals(family(id)) ? "takp" : "rof2");
    }
    synchronized String repo(String id) { return definitions.getProperty(id + ".repo", ""); }
    synchronized String ref(String id) { return definitions.getProperty(id + ".ref", ""); }
    synchronized WorldRequirements requirements(String id) throws IOException {
        if (!requirementsCache.containsKey(id)) requirementsCache.put(id,WorldRequirements.read(definitions,id,family(id)));
        return requirementsCache.get(id);
    }
    synchronized Properties definitions() {
        Properties copy = new Properties();
        copy.putAll(definitions);
        return copy;
    }
    synchronized List<String> ids() {
        List<String> result = new ArrayList<>(BUILT_INS);
        for (String id : OPTIONAL_IDS)
            if (definitions.containsKey(id + ".name")) result.add(id);
        return Collections.unmodifiableList(result);
    }

    static void validateName(String name) throws IOException {
        if (name == null || !name.equals(name.trim()) || name.isEmpty()
                || name.codePointCount(0, name.length()) > 40 || name.length() > 80)
            throw new IOException("Choose a world name of 1 to 40 characters");
        if (name.codePoints().anyMatch(c -> Character.isISOControl(c) || Character.getType(c) == Character.FORMAT
                || Character.getType(c) == Character.SURROGATE || c == 0x2028 || c == 0x2029))
            throw new IOException("Choose a single-line world name");
    }
    private static String nameKey(String name) {
        return Normalizer.normalize(name, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
    }

    static void validateDefinitions(Properties values) throws IOException {
        if (values.size() > OPTIONAL_IDS.size() * (7 + WorldRequirements.MAX_FILES * 8 + WorldRequirements.MAX_BUILDS * 2)) throw new IOException("Too many profile properties");
        for (Object key : values.keySet()) {
            if (!(key instanceof String) || !((String) key).matches("world[1-3][.](name|uuid|family|client|repo|ref|requirements[.].+)")
                    || !(values.get(key) instanceof String))
                throw new IOException("Unknown world profile property");
        }
        Set<String> names = new HashSet<>(Arrays.asList("triptych", "triptych (trasc custom)", "takp", "traditional", "custom"));
        for (String id : BUILT_INS) names.add(nameKey(label(id)));
        Set<String> uuids = new HashSet<>();
        for (String id : OPTIONAL_IDS) {
            String prefix = id + ".";
            if (values.stringPropertyNames().stream().noneMatch(key -> key.startsWith(prefix))) continue;
            String name = values.getProperty(prefix + "name");
            validateName(name);
            if (!names.add(nameKey(name))) throw new IOException("Choose a different world name");
            String uuid = values.getProperty(prefix + "uuid", "");
            if (!uuid.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}") || !uuids.add(uuid))
                throw new IOException("Invalid world identity");
            WorldRequirements.read(values, id, values.getProperty(prefix + "family"));
            validateRecipe(values.getProperty(prefix + "family"), values.getProperty(prefix + "client"),
                    values.getProperty(prefix + "repo", ""), values.getProperty(prefix + "ref", ""));
        }
    }

    static void validateRecipe(String family, String client, String repo, String ref) throws IOException {
        if (!BUILT_INS.contains(family) || !CLIENTS.contains(client) || "takp".equals(family) != "takp".equals(client))
            throw new IOException("Choose a client supported by the server template");
        if ("takp".equals(family) && (!repo.isEmpty() || !ref.isEmpty()))
            throw new IOException("The TAKP template uses its bundled source revision");
        if (!repo.isEmpty()) {
            String namePart = repo.substring(repo.lastIndexOf('/')+1);
            if (namePart.endsWith(".git")) namePart = namePart.substring(0, namePart.length()-4);
            if (!REPOSITORY.matcher(repo).matches() || namePart.isEmpty() || ".".equals(namePart) || "..".equals(namePart))
                throw new IOException("Use an HTTPS GitHub owner/repository URL");
        }
        if (!ref.isEmpty() && (repo.isEmpty() || !REVISION.matcher(ref).matches() || ref.contains("..")
                || ref.endsWith("/") || ref.endsWith(".") || ref.endsWith(".lock") || ref.contains(".lock/") || ref.contains("//") || ref.contains("/.")))
            throw new IOException("Enter a valid repository branch, tag or commit");
    }

    synchronized String create(String name, String family, String client, String repo, String ref) throws IOException {
        return create(name,family,client,repo,ref,null);
    }

    synchronized String create(String name, String family, String client, String repo, String ref,
                               WorldRequirements requirements) throws IOException {
        if (error != null) throw new IOException(error);
        if (switching || maintenance) throw new IOException("Wait for the active world operation");
        synchronized (REGISTRY_LOCK) {
            Properties next = loadDefinitions();
            boolean hasUnregisteredData = false;
            for (String id : OPTIONAL_IDS) {
                if (next.containsKey(id + ".name")) continue;
                Path directory = home(id).toPath();
                if (Files.exists(directory, LinkOption.NOFOLLOW_LINKS)) {
                    boolean empty = false;
                    if (Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
                        try (DirectoryStream<Path> contents = Files.newDirectoryStream(directory)) {
                            empty = !contents.iterator().hasNext();
                        }
                    }
                    if (!empty) {
                        hasUnregisteredData = true;
                        continue;
                    }
                }
                String prefix = id + ".";
                next.setProperty(prefix + "name", name == null ? "" : name.trim());
                next.setProperty(prefix + "family", family == null ? "" : family);
                next.setProperty(prefix + "client", client == null ? "" : client);
                next.setProperty(prefix + "uuid", UUID.randomUUID().toString());
                if (repo != null && !repo.trim().isEmpty()) next.setProperty(prefix + "repo",repo.trim());
                if (ref != null && !ref.trim().isEmpty()) next.setProperty(prefix + "ref",ref.trim());
                if (requirements != null) requirements.write(next,id);
                validateDefinitions(next);
                Files.createDirectories(base.toPath());
                Path temp = Files.createTempFile(base.toPath(), "new-worlds-", ".properties");
                try {
                    try (FileOutputStream out = new FileOutputStream(temp.toFile())) {
                        next.store(out, "TRASC world profiles");
                        out.getFD().sync();
                    }
                    Files.move(temp, new File(base, REGISTRY_FILE).toPath(),
                            StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                } finally { Files.deleteIfExists(temp); }
                definitions = next;
                requirementsCache.clear();
                return id;
            }
            if (hasUnregisteredData) throw new IOException("Remaining profile slots contain unregistered world files");
            throw new IOException("All three additional world slots are in use");
        }
    }
    File home(String id)throws IOException {
        valid(id);
        File home="custom".equals(id)?base:new File(base,"profiles/"+id);
        if(!"custom".equals(id)&&(Files.isSymbolicLink(new File(base,"profiles").toPath())||Files.isSymbolicLink(home.toPath())))throw new IOException("Profile home cannot be a symbolic link");
        return home;
    }
    synchronized Lease enter(String expected)throws IOException {
        if(error!=null)throw new IOException(error);
        if(switching)throw new IOException("World profile is switching. Wait a moment.");
        if(maintenance)throw new IOException("Storage cleanup is in progress. Wait a moment.");
        if(!current.equals(expected))throw new IOException("World profile changed. Reopen the screen and retry.");
        operations++;
        return new Lease();
    }
    final class Lease implements AutoCloseable {
        private boolean closed;
        @Override public void close(){synchronized(WorldProfiles.this){if(!closed){closed=true;operations--;WorldProfiles.this.notifyAll();}}}
    }
    synchronized void beginSwitch(String expected)throws IOException {
        if(error!=null)throw new IOException(error);
        if(maintenance)throw new IOException("Finish storage cleanup before switching worlds");
        if(switching||!current.equals(expected))throw new IOException("World profile changed. Refresh and retry.");
        // Short status reads may finish; active imports, exports and pickers must finish first.
        switching=true;
        long until=System.nanoTime()+1_000_000_000L;
        while(operations>0&&System.nanoTime()<until)try{wait(50);}catch(InterruptedException e){switching=false;Thread.currentThread().interrupt();throw new IOException("Profile switch interrupted",e);}
        if(operations>0){switching=false;throw new IOException("Close the client display and file picker, and finish transfers before switching worlds");}
    }
    synchronized void select(String id)throws IOException {
        if(!switching)throw new IOException("Profile switch is not locked");
        valid(id);
        if (!ids().contains(id)) throw new IOException("Create this world first");
        base.mkdirs();
        File temp=new File(base,"world-profile.properties.new");
        Properties p=new Properties();p.setProperty("active",id);
        try {
            try(FileOutputStream out=new FileOutputStream(temp)){p.store(out,"Selected TRASC world");out.getFD().sync();}
            Files.move(temp.toPath(),new File(base,"world-profile.properties").toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
            current=id;
        } finally {Files.deleteIfExists(temp.toPath());}
    }
    synchronized void endSwitch(){switching=false;notifyAll();}
    /** Caller already owns one Lease. Cleanup remains an immediate, non-waiting reservation. */
    synchronized void beginMaintenance()throws IOException {
        beginMaintenance(0,"Finish file transfers and close the file picker, then retry storage cleanup");
    }
    /** Drain requests already admitted when SAF resumes the launcher; stop new ones entering. */
    synchronized void beginSessionMaintenance()throws IOException {
        beginMaintenance(5000,"Finish the active operation and close any other file picker or client display, then retry the backup or restore");
    }
    private void beginMaintenance(long waitMillis,String message)throws IOException {
        if(switching||maintenance||operations<1)throw new IOException(message);
        maintenance=true;
        boolean acquired=false;
        try {
            long until=System.nanoTime()+waitMillis*1_000_000L;
            while(operations>1) {
                long remaining=until-System.nanoTime();
                if(remaining<=0)throw new IOException(message);
                try {wait(Math.max(1,Math.min(50,remaining/1_000_000L)));}
                catch(InterruptedException e){Thread.currentThread().interrupt();throw new InterruptedIOException("Session preparation interrupted; retry the backup or restore");}
            }
            acquired=true;
        } finally {if(!acquired){maintenance=false;notifyAll();}}
    }
    synchronized void endMaintenance(){maintenance=false;notifyAll();}
}
