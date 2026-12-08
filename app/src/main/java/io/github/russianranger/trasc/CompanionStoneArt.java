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

/** Optional, read-only StoneUI class art. Only the known first-frame layout is supported. */
final class CompanionStoneArt {
    static final int WIDTH = 43, HEIGHT = 85;
    private static final int SIDE = 256, HEADER = 18, IMAGE_END = HEADER + SIDE * SIDE * 4;
    private static final String[] CLASSES = {
            "Unknown", "Warrior", "Cleric", "Paladin", "Ranger", "Shadow Knight", "Druid", "Monk",
            "Bard", "Rogue", "Shaman", "Necromancer", "Wizard", "Magician", "Enchanter", "Beastlord", "Berserker"
    };

    static String className(int id) { return id > 0 && id < CLASSES.length ? CLASSES[id] : CLASSES[0]; }

    // Fast path for ordinary client folder names. Limit the case-insensitive fallback
    // even if the imported client contains an unusually large number of loose files.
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

    static int[] load(File work, int id) {
        if (id < 1 || id >= CLASSES.length || work == null) return null;
        String file = "STN_" + className(id).replace(" ", "").toLowerCase(Locale.ROOT) + "01.tga";
        try {
            Path ui = work.toPath();
            if (!Files.isDirectory(ui, NOFOLLOW_LINKS)) return null;
            for (String component : new String[]{"client", "current", "uifiles"}) {
                ui = child(ui, component);
                if (ui == null || !Files.isDirectory(ui, NOFOLLOW_LINKS)) return null;
            }
            try (DirectoryStream<Path> folders = Files.newDirectoryStream(ui)) {
                int left = 256, skins = 8;
                for (Path skin : folders) {
                    if (--left < 0 || Thread.currentThread().isInterrupted()) break;
                    if (!skin.getFileName().toString().toLowerCase(Locale.ROOT).startsWith("stoneui_")
                            || !Files.isDirectory(skin, NOFOLLOW_LINKS)) continue;
                    if (--skins < 0) break;
                    Path texture = child(skin, file);
                    if (texture == null || !Files.isRegularFile(texture, NOFOLLOW_LINKS)) continue;
                    int[] pixels = read(texture, id == 12);
                    if (pixels != null) return pixels;
                }
            }
        } catch (IOException | RuntimeException ignored) {
            // A missing, unreadable or replaced skin must never stop the game.
        }
        return null;
    }

    private static boolean fill(SeekableByteChannel source, ByteBuffer bytes) throws IOException {
        while (bytes.hasRemaining()) if (source.read(bytes) <= 0) return false;
        return true;
    }

    private static int[] read(Path texture, boolean wizard) throws IOException {
        try (SeekableByteChannel source = Files.newByteChannel(texture, StandardOpenOption.READ, NOFOLLOW_LINKS)) {
            if (source.size() < IMAGE_END || source.size() > IMAGE_END + 1024) return null;
            ByteBuffer h = ByteBuffer.allocate(HEADER).order(ByteOrder.LITTLE_ENDIAN);
            if (!fill(source, h) || h.get(0) != 0 || h.get(1) != 0 || h.get(2) != 2 ||
                    h.getShort(12) != SIDE || h.getShort(14) != SIDE || h.get(16) != 32 ||
                    (h.get(17) != 8 && h.get(17) != 40)) return null;
            // Uncompressed BGRA. Seek straight to the top 85 rows of a bottom-up atlas.
            boolean topDown = h.get(17) == 40;
            if (!topDown) source.position(HEADER + (SIDE - HEIGHT) * SIDE * 4);
            ByteBuffer rows = ByteBuffer.allocate(HEIGHT * SIDE * 4).order(ByteOrder.LITTLE_ENDIAN);
            if (!fill(source, rows)) return null;
            // StoneUI RoF2's first wizard frame starts at x=43 and is one pixel narrower.
            int x = wizard ? WIDTH : 0, width = wizard ? WIDTH - 1 : WIDTH;
            int[] pixels = new int[WIDTH * HEIGHT];
            int visible = 0;
            for (int y = 0; y < HEIGHT; y++) {
                int row = (topDown ? y : HEIGHT - 1 - y) * SIDE;
                for (int i = 0; i < width; i++) {
                    int pixel = rows.getInt((row + x + i) * 4);
                    pixels[y * WIDTH + i] = pixel;
                    if ((pixel >>> 24) >= 32) visible++;
                }
            }
            return visible >= 16 ? pixels : null;
        }
    }
}
