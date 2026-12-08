package io.github.russianranger.trasc;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Locale;

public final class CompanionStoneArtHostTest {
    static void require(boolean ok, String error) {
        if (!ok) throw new AssertionError(error);
    }

    static byte[] atlas(boolean topDown, int sheet, boolean rof2) {
        ByteBuffer bytes = ByteBuffer.allocate(18 + 256 * 256 * 4 + (rof2 ? 26 : 0)).order(ByteOrder.LITTLE_ENDIAN);
        bytes.put(2, (byte)2).putShort(12, (short)256).putShort(14, (short)256);
        bytes.put(16, (byte)32).put(17, (byte)((topDown ? 32 : 0) | (rof2 ? 8 : 0)));
        for (int y = 0; y < 256; y++) {
            for (int x = 0; x < 256; x++) {
                int row = topDown ? y : 255 - y;
                bytes.putInt(18 + (row * 256 + x) * 4, 0xff000000 | (x << 16) | (y << 8) | sheet);
            }
        }
        return bytes.array();
    }

    static void checkSequence(Path root, boolean rof2) throws Exception {
        int[] counts = {0,16,12,9,10,8,24,15,7,8,6,7,44,48,14,7,15};
        int total = 0;
        Path folder = Files.createDirectories(root.resolve(rof2 ? "companion-art" : "client/current/uifiles/Default"));
        for (int id = 1; id <= 16; id++) {
            for (int sheet=1; sheet<=CompanionStoneArt.sheets(id); sheet++) {
                String file = CompanionStoneArt.sheetName(id,sheet,rof2).toUpperCase(Locale.ROOT);
                Files.write(folder.resolve(file),atlas(sheet % 2 == 0,sheet,rof2));
            }
            CompanionStoneArt.Animation a = CompanionStoneArt.loadAnimation(root.toFile(),id);
            require(a != null && a.frames.length == counts[id], "Incorrect number of frames for "+id);
            total += a.frames.length;
            int ms = 0;
            for(int i = 0; i < a.frames.length; i++) {
                CompanionStoneArt.Frame cell = a.frames[i];
                require(cell != null && cell.pixels.length == cell.width * cell.height, "Empty cell");
                require(a.delays[i] == 125 || i == a.frames.length - 1, "Unexpected hold");
                ms += a.delays[i];
            }
            require(ms == (id == 2 ? 1500 : id == 12 ? 5500 : 6000), "Loop timing for class "+id);
            if(id == 6 || id == 7 || id == 9 || id == 14)
                require(a.frames[0] == a.frames[a.frames.length-1], "Missing return to first cell");
            if(id == 12) {
                require(a.frames[0].pixels[0] == (rof2 ? 0xff2b0001 : 0xff400001), "Wizard starts in column two");
                require(a.frames[0].width == (rof2 ? 42 : 64) && a.frames[0] == a.frames[8], "Repeated Wizard spell");
            }
            if(id == 13) {
                require(a.frames[7].height == (rof2 ? 86 : 128), "Unexpected last row height");
                require(a.frames[7].pixels[0] == (rof2 ? 0xff805501 : 0xffc08001), "Last cell origin");
                require(a.frames[8].pixels[0] == 0xff000002 && a.frames[16].pixels[0] == 0xff000003,
                        "Did not load all Magician sheets");
                require(a.frames[16] == a.frames[24] && a.frames[9] == a.frames[17], "Incorrect animation repeat");
            }
        }
        require(total == 250 && Files.list(folder).count() == 26, "Expected all 250 frames and 26 sheets");
    }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        checkSequence(root.resolve("rof"),true);
        checkSequence(root.resolve("classic"),false);
        Path ui = Files.createDirectories(root.resolve("client/current/UIFiles"));
        Path skin = Files.createDirectory(ui.resolve("StoneUI_RoF2_720_Mag"));
        Path texture = skin.resolve("STN_ShadOwKnIgHt01.TGA");
        for (boolean topDown : new boolean[]{false, true}) {
            byte[] data = atlas(topDown,1,true);
            Files.write(texture, data);
            int[] pixels = CompanionStoneArt.loadAnimation(root.toFile(), 5).frames[0].pixels;
            require(pixels.length == 43 * 85 && pixels[0] == 0xff000001 &&
                    pixels[43 * 85 - 1] == 0xff2a5401, "Incorrect class crop or BGRA order");
            require(Arrays.equals(data, Files.readAllBytes(texture)), "Modified imported artwork");
        }
        require(CompanionStoneArt.loadAnimation(root.toFile(), 0) == null, "Loaded an unknown class");
        require(CompanionStoneArt.loadAnimation(root.toFile(), 1) == null, "Loaded another class's art");
        Files.write(skin.resolve("STN_wizard01.tga"), atlas(false,1,true));
        require(CompanionStoneArt.loadAnimation(root.toFile(), 12) == null,"Accepted missing second sheet");
        Path imported = Files.createDirectories(root.resolve("companion-art"));
        Files.write(imported.resolve("STN_wizard02.tga"), atlas(false,2,true));
        require(CompanionStoneArt.loadAnimation(root.toFile(), 12) == null,"Mixed folders for one class");
        Path replacement = Files.write(imported.resolve("shadowknight01.tga"),atlas(true,1,false));
        require(CompanionStoneArt.loadAnimation(root.toFile(), 5).frames[0].width == 64,"Imported pack ignored");
        Files.delete(replacement);
        byte[] corrupt = atlas(false,1,true);
        corrupt[2] = 10;
        Files.write(texture, corrupt);
        require(CompanionStoneArt.loadAnimation(root.toFile(), 5) == null, "Accepted compressed pixels");
        Files.write(texture, new byte[17]);
        require(CompanionStoneArt.loadAnimation(root.toFile(), 5) == null, "Accepted truncation");
        Files.write(texture, Arrays.copyOf(atlas(false,1,true), 300000));
        require(CompanionStoneArt.loadAnimation(root.toFile(), 5) == null, "Accepted oversized input");
        byte[] empty = atlas(false,1,true);
        Arrays.fill(empty, 18, empty.length, (byte)0);
        Files.write(texture, empty);
        require(CompanionStoneArt.loadAnimation(root.toFile(), 5) == null, "Accepted blank art");
        Path other = Files.createDirectory(root.resolve("other"));
        Path outside = Files.write(other.resolve(texture.getFileName()), atlas(false,1,true));
        Files.delete(texture);
        Files.createSymbolicLink(texture, outside);
        Files.createSymbolicLink(ui.resolve("StoneUI_link"), other);
        require(CompanionStoneArt.loadAnimation(root.toFile(), 5) == null, "Followed link outside the client");
    }
}
