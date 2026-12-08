package io.github.russianranger.trasc;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

public final class CompanionStoneArtHostTest {
    static void require(boolean ok, String error) {
        if (!ok) throw new AssertionError(error);
    }

    static byte[] atlas(boolean topDown) {
        ByteBuffer bytes = ByteBuffer.allocate(18 + 256 * 256 * 4 + 26).order(ByteOrder.LITTLE_ENDIAN);
        bytes.put(2, (byte)2).putShort(12, (short)256).putShort(14, (short)256);
        bytes.put(16, (byte)32).put(17, (byte)(topDown ? 40 : 8));
        for (int y = 0; y < 256; y++) {
            for (int x = 0; x < 256; x++) {
                int row = topDown ? y : 255 - y;
                bytes.putInt(18 + (row * 256 + x) * 4, 0xff000078 | (x << 16) | (y << 8));
            }
        }
        return bytes.array();
    }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        Path ui = Files.createDirectories(root.resolve("client/current/UIFiles"));
        Path skin = Files.createDirectory(ui.resolve("StoneUI_RoF2_720_Mag"));
        Path texture = skin.resolve("STN_ShadOwKnIgHt01.TGA");
        for (boolean topDown : new boolean[]{false, true}) {
            byte[] data = atlas(topDown);
            Files.write(texture, data);
            int[] pixels = CompanionStoneArt.load(root.toFile(), 5);
            require(pixels != null && pixels.length == 43 * 85 && pixels[0] == 0xff000078 &&
                    pixels[43 * 85 - 1] == 0xff2a5478, "Incorrect class crop or BGRA order");
            require(Arrays.equals(data, Files.readAllBytes(texture)), "Modified imported artwork");
        }
        require(CompanionStoneArt.load(root.toFile(), 0) == null, "Loaded an unknown class");
        require(CompanionStoneArt.load(root.toFile(), 1) == null, "Loaded another class's art");
        Path wizard = skin.resolve("STN_wizard01.tga");
        Files.write(wizard, atlas(false));
        int[] spell = CompanionStoneArt.load(root.toFile(), 12);
        require(spell != null && spell[0] == 0xff2b0078 && spell[41] == 0xff540078 &&
                spell[42] == 0, "Wizard must start at x=43 and use 42 pixels");

        byte[] corrupt = atlas(false);
        corrupt[2] = 10;
        Files.write(texture, corrupt);
        require(CompanionStoneArt.load(root.toFile(), 5) == null, "Accepted compressed pixels");
        Files.write(texture, new byte[17]);
        require(CompanionStoneArt.load(root.toFile(), 5) == null, "Accepted truncation");
        Files.write(texture, Arrays.copyOf(atlas(false), 300000));
        require(CompanionStoneArt.load(root.toFile(), 5) == null, "Accepted oversized input");
        byte[] empty = atlas(false);
        Arrays.fill(empty, 18, empty.length, (byte)0);
        Files.write(texture, empty);
        require(CompanionStoneArt.load(root.toFile(), 5) == null, "Accepted blank art");

        Path other = Files.createDirectory(root.resolve("other"));
        Path outside = Files.write(other.resolve(texture.getFileName()), atlas(false));
        Files.delete(texture);
        Files.createSymbolicLink(texture, outside);
        Files.createSymbolicLink(ui.resolve("StoneUI_link"), other);
        require(CompanionStoneArt.load(root.toFile(), 5) == null, "Followed link outside the client");
    }
}
