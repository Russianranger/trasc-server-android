package io.github.russianranger.trasc;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

public final class CompanionAtlasHostTest {
    public static void main(String[] args)throws Exception{
        Path root=Path.of(args[0]);
        Path standard=Files.createDirectories(root.resolve("client/current/UIFiles/Default"));
        Path art=Files.createDirectories(root.resolve("companion-art"));

        byte[] tga=tga(256,true);
        paint(tga,0,0,40,40,0xffaabbcc);
        paint(tga,0,40,40,40,0xff123456);
        paint(tga,40,0,40,40,0xff234567);
        paint(tga,200,200,40,40,0xff445566);
        Files.write(standard.resolve("DRAGITEM1.TGA"),tga);
        Files.write(standard.resolve("Spells01.tga"),tga);
        byte[] upsideDown=tga(256,false);
        paint(upsideDown,0,0,40,40,0xffaaffcc);
        Files.write(standard.resolve("dragitem2.tga"),upsideDown);
        Files.write(standard.resolve("Spells02.tga"),upsideDown);
        CompanionAtlas supplier=new CompanionAtlas(root.toFile());
        equal(supplier.item(500),40,40,0xffaabbcc);
        equal(supplier.item(501),40,40,0xff123456);
        equal(supplier.item(506),40,40,0xff234567);
        equal(supplier.item(535),40,40,0xff445566);
        equal(supplier.item(536),40,40,0xffaaffcc);
        equal(supplier.spell(0),40,40,0xffaabbcc);
        equal(supplier.spell(1),40,40,0xff234567);
        equal(supplier.spell(6),40,40,0xff123456);
        equal(supplier.spell(36),40,40,0xffaaffcc);
        check(supplier.item(499)==null && supplier.item(1000000)==null && supplier.spell(-1)==null);
        check(supplier.item(502)==null); // transparent cell

        byte[] rof=tga(512,true);
        paint(rof,53,107,54,53,0xff314159);
        Files.write(art.resolve("STN_dragitem3.tga"),rof);
        byte[] gem=tga(512,true);
        paint(gem,48,37,48,38,0xff802040);
        Files.write(art.resolve("STN_gemicons01.tga"),gem);
        Files.write(art.resolve("STN_gemicons02.tga"),gem);
        supplier=new CompanionAtlas(root.toFile());
        equal(supplier.item(500+72+8),54,53,0xff314159);
        equal(supplier.spell(8),48,38,0xff802040);
        equal(supplier.spell(63+8),48,38,0xff802040);
        byte[] smaller=tga(256,true);
        paint(smaller,24,24,24,24,0xff393a3b);
        Files.write(standard.resolve("GemIcons01.tga"),smaller);
        Files.write(standard.resolve("GemIcons02.tga"),smaller);
        supplier=new CompanionAtlas(root.toFile());
        equal(supplier.spell(11),24,24,0xff393a3b);
        equal(supplier.spell(111),24,24,0xff393a3b);
        equal(supplier.spell(8),48,38,0xff802040); // transparent default, imported fallback

        Files.createSymbolicLink(art.resolve("dragitem4.tga"),standard.resolve("DRAGITEM1.TGA"));
        check(new CompanionAtlas(root.toFile()).item(608)==null);
        Files.write(art.resolve("dragitem5.tga"),Arrays.copyOf(tga,24));
        check(new CompanionAtlas(root.toFile()).item(644)==null);
        Files.write(art.resolve("dragitem6.tga"),new byte[2*1024*1024]);
        check(new CompanionAtlas(root.toFile()).item(680)==null);
        Path other=Files.createDirectory(root.resolve("other"));
        Files.createSymbolicLink(other.resolve("client"),root.resolve("client"));
        check(new CompanionAtlas(other.toFile()).item(500)==null);
        check(new CompanionAtlas(null).spell(11)==null);
        checkedDDS();
        checkedRLE();
        System.out.println("PASS local item and spell art, classic and RoF2 sizes, DDS, bounds and safe fallback");
    }
    private static void checkedDDS()throws Exception{
        for(int type:new int[]{1,3,5}){
            int block=type==1?8:16;
            ByteBuffer b=dds(128+4096*block);
            b.putInt(80,4).putInt(84,0x30545844+(type<<24));
            for(int n=0;n<4096;n++){
                int p=128+n*block;
                if(type==3)b.putLong(p,0x8888888888888888L);
                if(type==5)b.put(p,(byte)65);
                b.putShort(p+block-8,(short)0xf800);
            }
            equal(CompanionTexture.crop(b.array(),3,7,40,40),40,40,type==3?0x88ff0000:type==5?0x41ff0000:0xffff0000);
            int offset=128+block-8;
            b.putShort(offset,(short)0).putShort(offset+2,(short)0xffff).putInt(offset+4,0xffffffff);
            if(type==1)equal(CompanionTexture.crop(b.array(),0,0,4,4),4,4,0);
            else equal(CompanionTexture.crop(b.array(),0,0,4,4),4,4,type==3?0x88aaaaaa:0x41aaaaaa);
            reject(Arrays.copyOf(b.array(),136));
        }
        ByteBuffer rgb=dds(128+256*256*4);rgb.putInt(80,65).putInt(88,32).putInt(92,255).putInt(96,0xff00)
            .putInt(100,0xff0000).putInt(104,0xff000000);
        rgb.putInt(128+4*(4+8*256),0xffaabbcc);
        equal(CompanionTexture.crop(rgb.array(),4,8,1,1),1,1,0xffccbbaa);
        byte[] bad=rgb.array();rgb.putInt(12,8192);reject(bad);
        reject(new byte[0]);
    }
    private static void checkedRLE()throws Exception{
        byte[] data=Arrays.copyOf(tga(256,true),18+512*5);data[2]=10;
        for(int i=18;i<data.length;i+=5){
            data[i]=(byte)255;data[i+1]=32;data[i+2]=47;data[i+3]=61;data[i+4]=(byte)255;
        }
        equal(CompanionTexture.crop(data,80,10,40,40),40,40,0xff3d2f20);
        reject(Arrays.copyOf(data,data.length-1));
    }
    private static void reject(byte[] bad)throws Exception{
        try{CompanionTexture.crop(bad,0,0,40,40);throw new AssertionError("Malformed texture decoded");}
        catch(IOException expected){}
    }
    private static ByteBuffer dds(int length){
        return ByteBuffer.allocate(length).order(ByteOrder.LITTLE_ENDIAN)
            .putInt(0,0x20534444).putInt(4,124).putInt(12,256).putInt(16,256).putInt(76,32);
    }
    private static byte[] tga(int side,boolean top){
        ByteBuffer b=ByteBuffer.allocate(18+side*side*4).order(ByteOrder.LITTLE_ENDIAN);
        b.put(2,(byte)2).putShort(12,(short)side).putShort(14,(short)side)
            .put(16,(byte)32).put(17,(byte)(top?40:8));
        return b.array();
    }
    private static void paint(byte[] b,int x,int y,int w,int h,int argb){
        ByteBuffer bb=ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN);
        int side=bb.getShort(12);
        for(int j=y;j<y+h;j++)for(int i=x;i<x+w;i++)
            bb.putInt(18+4*(i+((b[17]&32)!=0?j:side-1-j)*side),argb);
    }
    private static void equal(CompanionAtlas.Tile tile,int width,int height,int color){
        check(tile!=null&&tile.width==width&&tile.height==height);
        for(int p:tile.pixels)if(p!=color)throw new AssertionError(Integer.toHexString(p)+" vs "+Integer.toHexString(color));
    }
    private static void check(boolean value){if(!value)throw new AssertionError("Unexpected sprite");}
}
