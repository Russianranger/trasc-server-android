package io.github.russianranger.trasc;

import java.io.File;
import java.io.IOException;
import java.util.Enumeration;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipException;
import java.util.zip.ZipFile;

/** Picker feedback before a fresh device has a runtime. Only central-directory
 * metadata is inspected here. The worker still validates the actual inputs
 * and available space before offering an install plan. */
final class SetupInputPreview {
    private static final String[] PARTS = {"content", "login", "player", "state", "system"};
    private static final String WRONG_PEQ =
        "The split PEQ database belongs to Traditional. Choose a full Triptych SQL or SQL.GZ database.";
    private static final String INCOMPLETE_PEQ =
        "Choose the complete Traditional PEQ ZIP with create_all_tables.sql and all five SQL parts.";
    private static final long MAX_CLIENT_BYTES = 40L << 30;
    private static final int MAX_FILES = 400000;

    private SetupInputPreview() {}

    static long inspect(File staged, String displayName, String kind, String profile) throws IOException {
        return inspect(staged, displayName, kind, profile, "takp".equals(profile) ? "takp" : "rof2");
    }

    static long inspect(File staged, String displayName, String kind, String profile, String clientType) throws IOException {
        String name = displayName.toLowerCase(Locale.ROOT);
        boolean client = "client".equals(kind);
        boolean traditional = "traditional".equals(profile);
        if (!client && "takp".equals(profile))
            throw new IOException("TAKP includes its database. Choose the Windows TAKP game ZIP under Client.");
        if (staged.length() == 0) throw new IOException("The selected file is empty. Choose another file.");
        if (!client && sql(name)) {
            if (part(name) != 0) throw new IOException(traditional ? INCOMPLETE_PEQ : WRONG_PEQ);
            return 0;
        }
        if (!name.endsWith(".zip"))
            throw new IOException(client ? "Choose a ZIP of the complete game folder." :
                "Choose a full database in SQL, SQL.GZ or ZIP format.");
        try (ZipFile zip = new ZipFile(staged)) {
            if (client && "hailstone".equals(clientType)) return hailstoneBytes(zip);
            if (client) return clientBytes(zip, "takp".equals(clientType));
            checkDatabase(zip, traditional);
            return 0;
        } catch (ZipException | IllegalArgumentException e) {
            throw new IOException("Choose a readable, unencrypted ZIP of the " +
                (client ? "complete game folder." : "world database."), e);
        }
    }

    private static boolean sql(String name) {
        return name.endsWith(".sql") || name.endsWith(".sql.gz");
    }

    private static int part(String name) {
        if (name.endsWith(".gz")) name = name.substring(0, name.length() - 3);
        if (name.equals("create_all_tables.sql")) return 1;
        for (int i = 0; i < PARTS.length; i++)
            if (name.equals("create_tables_" + PARTS[i] + ".sql")) return 2 << i;
        return 0;
    }

    private static void checkDatabase(ZipFile zip, boolean traditional) throws IOException {
        int parts = 0;
        boolean otherSql = false;
        for (Enumeration<? extends ZipEntry> entries = zip.entries(); entries.hasMoreElements();) {
            ZipEntry entry = entries.nextElement();
            if (entry.isDirectory() || entry.getSize() == 0) continue;
            String path = entry.getName();
            String name = path.substring(path.lastIndexOf('/') + 1).toLowerCase(Locale.ROOT);
            if (!sql(name)) continue;
            int marker = part(name);
            parts |= marker;
            otherSql |= marker == 0;
        }
        if ((parts & 1) != 0 || (parts != 0 && !otherSql)) {
            if (!traditional) throw new IOException(WRONG_PEQ);
            if (parts != (1 << (PARTS.length + 1)) - 1) throw new IOException(INCOMPLETE_PEQ);
        } else if (!otherSql) {
            throw new IOException("No SQL database found. Choose a ZIP with a full SQL or SQL.GZ database.");
        }
    }

    // Hailstone's renderer and its owned EQ data can be selected in two separate ZIPs.
    // Validate layout here; the worker inspects executable headers/build evidence before activation.
    private static long hailstoneBytes(ZipFile zip) throws IOException {
        if (zip.size() > MAX_FILES) throw new IOException("The game ZIP contains too many files.");
        String program = null, assets = null;
        long total = 0;
        for (Enumeration<? extends ZipEntry> entries = zip.entries(); entries.hasMoreElements();) {
            ZipEntry entry = entries.nextElement();
            long size = entry.getSize();
            if (size < 0 || size > MAX_CLIENT_BYTES - total)
                throw new IOException("The game ZIP exceeds the supported extraction size.");
            total += size;
            if (size == 0 || entry.isDirectory()) continue;
            String path = entry.getName().toLowerCase(Locale.ROOT);
            int start = path.lastIndexOf('/') + 1;
            String file = path.substring(start);
            if (file.equals("hailstone.exe") || file.equals("hailstone")) {
                if (program != null) throw new IOException("Choose one Hailstone program package at a time.");
                program = path.substring(0, start);
            }
            if (file.equals("eqlsstr_us.txt")) {
                if (assets != null) throw new IOException("Choose one game asset directory at a time.");
                assets = path.substring(0, start);
            }
        }
        if (program == null && assets == null)
            throw new IOException("Choose the Hailstone program ZIP or a complete owned RoF2 or Live game asset ZIP.");
        boolean ui = false, shaders = false, spells = false, models = false;
        for (Enumeration<? extends ZipEntry> entries = zip.entries(); entries.hasMoreElements();) {
            ZipEntry entry = entries.nextElement();
            if (entry.getSize() == 0 || entry.isDirectory()) continue;
            String path = entry.getName().toLowerCase(Locale.ROOT);
            if (program != null) {
                ui |= path.equals(program + "ui/modern/ui.ini");
                shaders |= path.startsWith(program + "shaders/") && path.endsWith(".spv");
            }
            if (assets != null) {
                spells |= path.equals(assets + "spells_us.txt");
                models |= path.equals(assets + "global_chr.s3d");
            }
        }
        if (program != null && !(ui && shaders))
            throw new IOException("Choose the full Hailstone program folder with its UI and compiled shaders.");
        if (assets != null && !(spells && models))
            throw new IOException("Choose the complete owned game assets folder including spells and zone models.");
        if (assets != null && program != null && !assets.startsWith(program))
            throw new IOException("Choose the Hailstone program and the game assets as separate ZIPs.");
        return total;
    }

    private static long clientBytes(ZipFile zip, boolean takp) throws IOException {
        String root = null;
        long total = 0;
        if (zip.size() > MAX_FILES) throw new IOException("The game ZIP contains too many files.");
        for (Enumeration<? extends ZipEntry> entries = zip.entries(); entries.hasMoreElements();) {
            ZipEntry entry = entries.nextElement();
            long size = entry.getSize();
            if (size < 0 || size > MAX_CLIENT_BYTES - total)
                throw new IOException("The game ZIP exceeds the supported extraction size.");
            total += size;
            if (entry.isDirectory() || size == 0) continue;
            String path = entry.getName();
            int start = path.lastIndexOf('/') + 1;
            if (path.substring(start).equalsIgnoreCase("eqgame.exe")) {
                if (root != null) throw new IOException("Choose a single game folder with only one eqgame.exe.");
                root = path.substring(0, start);
            }
        }
        if (root == null) throw new IOException("Choose a complete game ZIP containing eqgame.exe.");
        // A second pass avoids keeping the names of every zone and texture in memory.
        boolean mac = false, gfx = false, main = false, strings = false, zones = false, spells = false;
        for (Enumeration<? extends ZipEntry> entries = zip.entries(); entries.hasMoreElements();) {
            ZipEntry entry = entries.nextElement();
            String path = entry.getName();
            if (entry.getSize() == 0 || !path.startsWith(root) || path.lastIndexOf('/') + 1 != root.length()) continue;
            String name = path.substring(root.length()).toLowerCase(Locale.ROOT);
            mac |= name.equals("eqmac.exe");
            gfx |= name.equals("eqgfx_dx8.dll");
            main |= name.equals("eqmain.dll");
            strings |= name.equals("eqstr_en.txt");
            spells |= name.equals("spells_en.txt") || name.equals("spells_us.txt");
            zones |= name.endsWith(".s3d") || (!takp && name.endsWith(".eqg"));
        }
        if (takp && !(mac && gfx && main && strings))
            throw new IOException("Choose the complete Windows TAKP 2.1 or 2.2 ZIP including eqmac.exe.");
        if (takp && !spells)
            throw new IOException("Choose a complete TAKP ZIP with spells_en.txt or the legacy spells_us.txt.");
        if (!takp && mac && gfx)
            throw new IOException("This client belongs to TAKP. Choose a Rain of Fear II client ZIP for this world.");
        if (!zones) throw new IOException("Choose the complete game folder with its zone and model files.");
        return total;
    }
}
