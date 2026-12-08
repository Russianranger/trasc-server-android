package io.github.russianranger.trasc;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.os.SystemClock;
import java.io.File;
import java.util.function.Consumer;

import static io.github.russianranger.trasc.CompanionWindowFinder.Box;

/**
 * An explicit tap may open a new window anywhere on the main game surface.
 * Compare two stable samples with the pre-click frame, and suggest a temporary
 * viewport only. Never click or confirm a game dialog from visual inference.
 */
final class CompanionFocus {
    interface Focus { void show(float left,float top,float width,float height,boolean item); }
    private static final int WIDTH=224;
    private final CompanionMirror owner;
    private final Focus focus;
    private final Consumer<String> info;
    private final Paint samplePaint=new Paint(Paint.FILTER_BITMAP_FLAG);
    private Bitmap small;
    private Canvas canvas;
    private int[] before,after;
    private int width,height,rows;
    private Box last;
    private long since;
    private boolean waiting;
    private int generation;
    private Thread lookup;
    boolean follow=true;
    CompanionFocus(CompanionMirror view,Focus focus,Consumer<String> info){
        owner=view;this.focus=focus;this.info=info;
    }
    void stop(){
        waiting=false;last=null;generation++;
        if(lookup!=null)lookup.interrupt();
        lookup=null;
    }
    private void sample(Bitmap frame,int[] out){
        canvas.drawBitmap(frame,null,new Rect(0,0,WIDTH,rows),samplePaint);
        small.getPixels(out,0,WIDTH,0,0,WIDTH,rows);
    }
    void watch(Bitmap frame){
        stop();
        if(!follow||frame==null||frame.getWidth()<240||frame.getHeight()<145)return;
        width=frame.getWidth();height=frame.getHeight();
        int h=Math.min(224,Math.max(48,Math.round((float)height*WIDTH/width)));
        if(rows!=h){
            rows=h;
            small=Bitmap.createBitmap(WIDTH,rows,Bitmap.Config.ARGB_8888);
            canvas=new Canvas(small);before=new int[WIDTH*rows];after=new int[WIDTH*rows];
        }
        sample(frame,before);waiting=true;since=SystemClock.uptimeMillis();
    }
    void inspect(Bitmap frame){
        if(!waiting)return;
        long age=SystemClock.uptimeMillis()-since;
        if(!follow||age>1450||frame.getWidth()!=width||frame.getHeight()!=height){stop();return;}
        if(age<155)return;
        sample(frame,after);
        Box b=CompanionWindowFinder.detect(before,after,WIDTH,rows);
        if(b!=null&&b.near(last)){
            stop();
            float dx=(float)width/WIDTH,dy=(float)height/rows;
            focus.show(b.x*dx,b.y*dy,b.w*dx,b.h*dy,false);
        }else last=b;
    }
    void locate(File work,int icon,Bitmap frame){
        stop();
        if(frame==null||frame.getWidth()>2048||frame.getHeight()>1536||work==null||icon<=0){
            info.accept("Open the bag in EQ. Tap Focus, then point to it.");return;
        }
        final int w=frame.getWidth(),h=frame.getHeight(),ticket=generation;
        int[] pixels=new int[w*h];
        frame.getPixels(pixels,0,w,0,0,w,h);
        info.accept("Looking for the visible item icon…");
        lookup=new Thread(()->{
            Box found=null;
            try {
                Bitmap art=CompanionIcons.itemBitmap(work,icon);
                if(art!=null&&art.getWidth()==art.getHeight()&&art.getWidth()<=128){
                    int size=art.getWidth();
                    int[] img=new int[size*size];
                    art.getPixels(img,0,size,0,0,size,size);
                    found=CompanionWindowFinder.locate(pixels,w,h,img,size);
                }
            }catch(RuntimeException ignored){ /* Client icon unavailable. Keep manual focus. */ }
            if(Thread.currentThread().isInterrupted())return;
            Box match=found;
            owner.post(()->{
                if(ticket!=generation||!owner.isAttachedToWindow())return;
                lookup=null;
                if(match!=null&&owner.sameRegion(pixels,w,h,match)){
                    focus.show(match.x,match.y,match.w,match.h,true);
                }else info.accept("No unique icon visible. Open its bag or tap Focus.");
            });
        },"TRASC item locator");
        lookup.setPriority(Thread.MIN_PRIORITY);
        lookup.start();
    }
}
