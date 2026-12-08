package io.github.russianranger.trasc;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.SeekableByteChannel;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;

import static java.nio.file.LinkOption.NOFOLLOW_LINKS;

/** Read one tile at a time from a local UI. All file access runs on the icon worker. */
final class CompanionAtlas {
    private static final Pattern SHEET = Pattern.compile(
            "(?:stn_)?(?:dragitem[0-9]{1,3}|gemicons0?[1-3]|spells0?[1-7])\\.(?:dds|tga)");
    private final File work;
    private final List<Map<String,Path>> dirs = new ArrayList<>();
    private boolean indexed;
    private final Map<Path,byte[]> cache = new LinkedHashMap<Path,byte[]>(4,.75f,true) {
        @Override protected boolean removeEldestEntry(Map.Entry<Path,byte[]> e) { return size()>2; }
    };

    CompanionAtlas(File work) { this.work = work; }

    static final class Tile {
        final int width, height;
        final int[] pixels;
        Tile(int width,int height) {
            this.width=width;
            this.height=height;
            this.pixels=new int[width*height];
        }
        boolean visible() {
            for(int c:pixels) if ((c>>>24)>16) return true;
            return false;
        }
    }

    private static boolean stopped() { return Thread.currentThread().isInterrupted(); }

    private Path directory(Path parent,String name) throws IOException {
        if (parent==null || !Files.isDirectory(parent,NOFOLLOW_LINKS))return null;
        Path child=parent.resolve(name);
        if(Files.isDirectory(child,NOFOLLOW_LINKS))return child;
        try(DirectoryStream<Path> entries=Files.newDirectoryStream(parent)){
            int left=12000;
            for(Path entry:entries){
                if(--left<0||stopped())break;
                if(name.equalsIgnoreCase(entry.getFileName().toString())&&Files.isDirectory(entry,NOFOLLOW_LINKS))
                    return entry;
            }
        }
        return null;
    }
    private void add(Path dir){
        if(dir==null||!Files.isDirectory(dir,NOFOLLOW_LINKS))return;
        Map<String,Path> files=new HashMap<>();
        try(DirectoryStream<Path> entries=Files.newDirectoryStream(dir)){
            int left=6000;
            for(Path p:entries){
                if(--left<0||stopped())return;
                String f=p.getFileName().toString().toLowerCase(Locale.ROOT);
                if(SHEET.matcher(f).matches()&&Files.isRegularFile(p,NOFOLLOW_LINKS))files.put(f,p);
            }
        }catch(IOException ignored){return;}
        if(!files.isEmpty())dirs.add(files);
    }
    private void index(){
        if(indexed)return;
        indexed=true;
        if(work==null||!Files.isDirectory(work.toPath(),NOFOLLOW_LINKS))return;
        Path root=work.toPath(),ui=null;
        try{
            ui=directory(directory(directory(root,"client"),"current"),"uifiles");
            add(directory(ui,"default"));
        }catch(IOException ignored){}
        add(root.resolve("companion-art"));
        if(ui==null)return;
        try(DirectoryStream<Path> skins=Files.newDirectoryStream(ui)){
            int folders=256, matches=5;
            for(Path skin:skins){
                if(--folders<0||matches==0||stopped())break;
                if(skin.getFileName().toString().toLowerCase(Locale.ROOT).startsWith("stone")){
                    add(skin);matches--;
                }
            }
        }catch(IOException ignored){}
    }

    private byte[] read(Path p) throws IOException {
        byte[] hit=cache.get(p);
        if(hit!=null)return hit;
        // Recheck each ancestor after indexing. A newly replaced skin must not
        // turn one of our known names into a read of an unrelated file.
        Path dir=work.toPath();
        for(Path part:dir.relativize(p.getParent())){
            dir=dir.resolve(part);
            if(!Files.isDirectory(dir,NOFOLLOW_LINKS))return null;
        }
        if(!Files.isRegularFile(p,NOFOLLOW_LINKS))return null;
        try(SeekableByteChannel in=Files.newByteChannel(p,StandardOpenOption.READ,NOFOLLOW_LINKS)){
            long size=in.size();
            if(size<18||size>1536*1024)return null;
            ByteBuffer data=ByteBuffer.allocate((int)size);
            while(data.hasRemaining())if(stopped()||in.read(data)<=0)return null;
            cache.put(p,data.array());
            return data.array();
        }
    }

    // A_DragItem starts at EQ item icon 500 and fills each of six columns
    // top to bottom. Spell gems and spellbook art are instead row-major.
    Tile item(int icon) {
        if(icon<500||icon>=500+36*999)return null;
        int cell=icon-500;
        index();
        for(Map<String,Path> files:dirs){
            Tile t=sheet(files,"dragitem",cell,6,6,40,40,true,256);
            if(t!=null)return t;
        }
        return null;
    }
    Tile spell(int icon) {
        if(icon<0||icon>=300)return null;
        index();
        for(Map<String,Path> files:dirs){
            // Stock gemicons use 24px cells in 256px, StoneUI uses 72 x 56
            // cells in 512px. Choose the sheet using its family before cropping.
            boolean stone=files.containsKey("stn_gemicons01.tga")||files.containsKey("stn_gemicons01.dds");
            if(!stone){
                Path first=files.get("gemicons01.tga");
                if(first==null)first=files.get("gemicons01.dds");
                if(first!=null)try{
                    byte[] image=read(first);
                    stone=image!=null&&CompanionTexture.side(image)==512;
                }catch(IOException ignored){}
            }
            Tile t=stone?sheet(files,"gemicons",icon,7,9,72,56,false,512):
                         sheet(files,"gemicons",icon,10,10,24,24,false,256);
            if(t==null)t=sheet(files,"spells",icon,6,6,40,40,false,256);
            if(t!=null)return t;
        }
        return null;
    }
    private Tile sheet(Map<String,Path> files,String family,int cell,int columns,int rows,
                       int width,int height,boolean vertical,int base) {
        int number=1+cell/(columns*rows);
        int x=vertical?cell/rows%columns:cell%columns;
        int y=vertical?cell%rows:cell/columns%rows;
        String name=family+(vertical?"":"0")+number;
        for(String prefix:new String[]{"","stn_"}){
            for(String ext:new String[]{".dds",".tga"}){
                if(stopped())return null;
                Path file=files.get(prefix+name+ext);
                if(file==null && !vertical)file=files.get(prefix+family+number+ext);
                if(file==null)continue;
                try{
                    byte[] bytes=read(file);
                    if(bytes==null)continue;
                    int side=CompanionTexture.side(bytes);
                    // The RoF2 port resized artwork into the upper-left 2/3 of
                    // its original canvas, leaving the rest transparent.
                    double scale=(double)side/base*(prefix.isEmpty()?1.0:2.0/3.0);
                    int left=(int)Math.round(x*width*scale),top=(int)Math.round(y*height*scale);
                    int right=(int)Math.round((x+1)*width*scale),bottom=(int)Math.round((y+1)*height*scale);
                    Tile tile=CompanionTexture.crop(bytes,left,top,right-left,bottom-top);
                    if(tile!=null&&tile.visible())return tile;
                }catch(IOException ignored){ /* Try another installed copy. */ }
            }
        }
        return null;
    }
}
