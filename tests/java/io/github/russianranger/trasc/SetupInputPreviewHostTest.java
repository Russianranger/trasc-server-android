package io.github.russianranger.trasc;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

public final class SetupInputPreviewHostTest {
    private static File zip(File file, String... names) throws IOException {
        try (ZipOutputStream out = new ZipOutputStream(Files.newOutputStream(file.toPath()))) {
            for (String name : names) {
                out.putNextEntry(new ZipEntry(name));
                out.write(new byte[256]);
                out.closeEntry();
            }
        }
        return file;
    }

    private static void reject(File file, String name, String kind, String profile, String message) throws IOException {
        try {
            SetupInputPreview.inspect(file, name, kind, profile);
            throw new AssertionError("Accepted unexpected " + profile + " input " + name);
        } catch (IOException expected) {
            if (!expected.getMessage().contains(message)) throw expected;
        }
    }

    public static void main(String[] args) throws Exception {
        File staged = File.createTempFile("picker-preview-", ".zip");
        try {
            zip(staged, "game/EQGame.exe", "game/start.eqg", "game/Resources/skillcaps.txt");
            for (String profile : new String[]{"custom", "traditional"}) {
                if (SetupInputPreview.inspect(staged, "my-game.ZIP", "client", profile) != 768)
                    throw new AssertionError("Wrong unpacked client size");
            }
            reject(staged, "game.zip", "client", "takp", "eqmac.exe");
            if (SetupInputPreview.inspect(staged, "game.zip", "client", "traditional", "tob") != 768)
                throw new AssertionError("ToB owned client ZIP rejected by metadata preview");
            reject(staged, "game.zip", "database", "custom", "No SQL");
            zip(staged, "eqgame.exe", "EQMAC.EXE", "eqmain.dll", "eqgfx_dx8.dll", "eqstr_en.txt", "start.s3d");
            reject(staged, "takp.zip", "client", "takp", "spells_en.txt");
            zip(staged, "eqgame.exe", "eqmac.exe", "eqmain.dll", "eqgfx_dx8.dll", "eqstr_en.txt", "spells_us.txt", "start.eqg");
            reject(staged, "takp.zip", "client", "takp", "zone");
            zip(staged, "eqgame.exe", "eqmac.exe", "eqmain.dll", "eqgfx_dx8.dll", "eqstr_en.txt", "spells_en.txt", "start.s3d");
            SetupInputPreview.inspect(staged, "takp.zip", "client", "takp");
            reject(staged, "takp.zip", "client", "traditional", "Rain of Fear II");
            reject(zip(staged, "start.eqg"), "game.zip", "client", "custom", "eqgame.exe");
            reject(zip(staged, "eqgame.exe", "other/eqgame.exe"), "game.zip", "client", "custom", "one eqgame.exe");
            reject(zip(staged, "eqgame.exe", "other/start.eqg"), "game.zip", "client", "traditional", "zone");
            zip(staged, "peq/create_all_tables.sql", "peq/create_tables_player.sql", "peq/create_tables_content.sql",
                "peq/create_tables_state.sql", "peq/create_tables_login.sql", "peq/create_tables_system.sql");
            reject(staged, "peq.zip", "database", "custom", "Traditional");
            SetupInputPreview.inspect(staged, "peq.zip", "database", "traditional");
            reject(zip(staged, "create_all_tables.sql", "create_tables_player.sql"),
                    "part.zip", "database", "traditional", "all five");
            zip(staged, "data/release-peq.sql.gz");
            SetupInputPreview.inspect(staged, "release-peq.zip", "database", "custom");
            Files.writeString(staged.toPath(), "SQL fixture");
            reject(staged, "create_tables_state.sql", "database", "custom", "Triptych");
            reject(staged, "create_tables_content.sql.gz", "database", "traditional", "all five");
            reject(staged, "damaged.zip", "client", "takp", "readable");
            SetupInputPreview.inspect(staged, "full.sql", "database", "custom");
            SetupInputPreview.inspect(staged, "full.sql.gz", "database", "traditional");
            if (!"SQL fixture".equals(Files.readString(staged.toPath()))) throw new AssertionError("Input modified");
            zip(staged, "Hailstone/hailstone.exe", "Hailstone/ui/modern/ui.ini", "Hailstone/shaders/scene.spv");
            if (SetupInputPreview.inspect(staged, "program.zip", "client", "traditional", "hailstone") != 768)
                throw new AssertionError("Hailstone program ZIP rejected");
            zip(staged, "owned/eqlsstr_us.txt", "owned/spells_us.txt", "owned/global_chr.s3d");
            if (SetupInputPreview.inspect(staged, "data.zip", "client", "custom", "hailstone") != 768)
                throw new AssertionError("Separate game assets ZIP rejected");
            zip(staged, "Hailstone/hailstone.exe");
            try {
                SetupInputPreview.inspect(staged, "bad.zip", "client", "custom", "hailstone");
                throw new AssertionError("Accepted an incomplete Hailstone program");
            } catch (IOException expected) {
                if (!expected.getMessage().contains("shaders")) throw expected;
            }
        } finally {
            Files.deleteIfExists(staged.toPath());
        }
        System.out.println("PASS: offline guided picker ZIP metadata, client size and profile-specific database checks");
    }
}
