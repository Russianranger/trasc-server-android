package io.github.russianranger.trasc;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.SeekableByteChannel;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Locale;

import static java.nio.file.LinkOption.NOFOLLOW_LINKS;

/** Read-only EQ class animations. Texture bytes always come from the player's own files. */
final class CompanionStoneArt {
    private static final int SIDE = 256, HEADER = 18, IMAGE_END = HEADER + SIDE * SIDE * 4;
    private static final String[] CLASSES = {
            "Unknown", "Warrior", "Cleric", "Paladin", "Ranger", "Shadow Knight", "Druid", "Monk",
            "Bard", "Rogue", "Shaman", "Necromancer", "Wizard", "Magician", "Enchanter", "Beastlord", "Berserker"
    };

    // A_ClassAnim01..16 and STN_A_ClassAnim01..16 share the same timed sequence.
    // Each atlas has 4 columns and 2 rows. 0..7 are sheet 1, 8..f sheet 2, g sheet 3.
    // Preserve the return paths, repeated spells and end-of-loop holds from the EQ animations.
    private static final String[] ORDER = {
            "", "0123456789abcdef", "0123456789ab", "012345678", "0123456789",
            "01234567", "0123456789abba9876543210", "0123456789abcd0", "0123456",
            "01234560", "012345", "0123456", "12345678123123123123123123123123123123123123",
            "0123456789abcdefg9abcdefg9abcdefg9abcdefg9abcdef", "01234566543210", "0123456", "0123456789abcde"
    };
    private static final int[] ROF_COLUMNS = {0, 43, 85, 128, 171};

    static String className(int id) { return id > 0 && id < CLASSES.length ? CLASSES[id] : CLASSES[0]; }

    static int sheets(int id) {
        if (id < 1 || id >= ORDER.length) return 0;
        return id == 13 ? 3 : ORDER[id].indexOf('8') >= 0 ? 2 : 1;
    }

    static String sheetName(int id, int sheet, boolean rof2) {
        if (sheet < 1 || sheet > sheets(id)) throw new IllegalArgumentException("Invalid class texture");
        return (rof2 ? "STN_" : "") + className(id).replace(" ", "").toLowerCase(Locale.ROOT) + "0" + sheet + ".tga";
    }

    static final class Frame {
        final int width, height;
        final int[] pixels;

        Frame(int width, int height) {
            this.width = width;
            this.height = height;
            this.pixels = new int[width * height];
        }
    }

    static final class Animation {
        final Frame[] frames;
        final int[] delays;
        Animation(int id) {
            frames = new Frame[ORDER[id].length()];
            delays = new int[frames.length];
            java.util.Arrays.fill(delays, 125);
            if (id != 2 && id != 12) delays[frames.length - 1] = 6000 - 125 * (frames.length - 1);
        }
    }

    private static Path child(Path parent, String name) throws IOException {
        Path exact = parent.resolve(name);
        if (Files.exists(exact, NOFOLLOW_LINKS)) return exact;
        try (DirectoryStream<Path> children = Files.newDirectoryStream(parent)) {
            int left = 4096;
            for (Path entry : children) {
                if (--left < 0 || Thread.currentThread().isInterrupted()) break;
                if (name.equalsIgnoreCase(entry.getFileName().toString())) return entry;
            }
        }
        return null;
    }

    static Animation loadAnimation(File work, int id) {
        if (sheets(id) == 0 || work == null) return null;
        try {
            Path ui = work.toPath();
            if (!Files.isDirectory(ui, NOFOLLOW_LINKS)) return null;
            Path imported = ui.resolve("companion-art");
            Animation art = readSet(imported, id, true);
            if (art == null) art = readSet(imported, id, false);
            if (art != null) return art;
            for (String component : new String[]{"client", "current", "uifiles"}) {
                ui = child(ui, component);
                if (ui == null || !Files.isDirectory(ui, NOFOLLOW_LINKS)) return null;
            }
            try (DirectoryStream<Path> folders = Files.newDirectoryStream(ui)) {
                int left = 256, skins = 8;
                for (Path skin : folders) {
                    if (--left < 0 || Thread.currentThread().isInterrupted()) break;
                    String name = skin.getFileName().toString().toLowerCase(Locale.ROOT);
                    if (!name.startsWith("stone") || !Files.isDirectory(skin, NOFOLLOW_LINKS)) continue;
                    if (--skins < 0) break;
                    art = readSet(skin, id, true);
                    if (art == null) art = readSet(skin, id, false);
                    if (art != null) return art;
                }
            }
            Path standard = child(ui, "default");
            if (standard != null) return readSet(standard, id, false);
        } catch (IOException | RuntimeException ignored) {
            // A missing, unreadable or replaced skin must never stop the game.
        }
        return null;
    }

    /** A partial animation is never mixed with another skin or rendered as a still image. */
    static Animation readSet(Path folder, int id, boolean rof2) {
        if (sheets(id) == 0 || folder == null || !Files.isDirectory(folder, NOFOLLOW_LINKS)) return null;
        try {
            String order = ORDER[id];
            Animation result = new Animation(id);
            Frame[] cells = new Frame[sheets(id) * 8];
            for (int sheet = 1; sheet <= sheets(id); sheet++) {
                if (Thread.currentThread().isInterrupted()) return null;
                Path texture = child(folder, sheetName(id, sheet, rof2));
                if (texture == null || !Files.isRegularFile(texture, NOFOLLOW_LINKS)) return null;
                ByteBuffer data = read(texture);
                if (data == null) return null;
                for (int i = 0; i < order.length(); i++) {
                    int cell = Character.digit(order.charAt(i), 17);
                    if (cell / 8 != sheet - 1) continue;
                    if (cells[cell] == null) cells[cell] = crop(data, cell % 8, rof2);
                    if (cells[cell] == null) return null;
                    result.frames[i] = cells[cell];
                }
            }
            return result;
        } catch (IOException | RuntimeException ignored) {
            return null;
        }
    }

    private static ByteBuffer read(Path texture) throws IOException {
        try (SeekableByteChannel source = Files.newByteChannel(texture, StandardOpenOption.READ, NOFOLLOW_LINKS)) {
            if (source.size() < IMAGE_END || source.size() > IMAGE_END + 1024) return null;
            ByteBuffer data = ByteBuffer.allocate(IMAGE_END).order(ByteOrder.LITTLE_ENDIAN);
            while (data.hasRemaining()) {
                if (Thread.currentThread().isInterrupted() || source.read(data) <= 0) return null;
            }
            // Plain 32-bit BGRA with either origin. Classic TGA declares 0 alpha bits
            // but stores a real alpha channel, while the RoF2 sheets explicitly declare 8.
            int descriptor = data.get(17) & 255;
            if (data.get(0) != 0 || data.get(1) != 0 || data.get(2) != 2 ||
                    data.getShort(12) != SIDE || data.getShort(14) != SIDE || data.get(16) != 32 ||
                    (descriptor & ~0x28) != 0) return null;
            return data;
        }
    }

    private static Frame crop(ByteBuffer data, int cell, boolean rof2) {
        int col = cell % 4, row = cell / 4;
        int x = rof2 ? ROF_COLUMNS[col] : col * 64;
        int y = rof2 ? row * 85 : row * 128;
        int width = rof2 ? ROF_COLUMNS[col + 1] - x : 64;
        int height = rof2 ? 85 + row : 128;
        boolean topDown = (data.get(17) & 32) != 0;
        Frame frame = new Frame(width, height);
        int visible = 0;
        for (int j = 0; j < height; j++) {
            int line = (topDown ? y + j : SIDE - 1 - y - j) * SIDE;
            for (int i = 0; i < width; i++) {
                int pixel = data.getInt(HEADER + (line + x + i) * 4);
                frame.pixels[j * width + i] = pixel;
                if ((pixel >>> 24) >= 32) visible++;
            }
        }
        return visible >= 16 ? frame : null;
    }
}
