package io.github.russianranger.trasc;

import android.graphics.Bitmap;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.view.View;
import android.widget.ImageView;

import java.io.File;
import java.lang.ref.WeakReference;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** Main-thread bindings for local EQ icon sheets. Recycled cells never receive a stale result. */
final class CompanionIcons implements AutoCloseable {
    private final File work;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Map<ImageView,Binding> pending=new WeakHashMap<>();
    private final LruCache<Integer,Bitmap> cache=new LruCache<Integer,Bitmap>(1024*1024){
        @Override protected int sizeOf(Integer id,Bitmap image){return image.getAllocationByteCount();}
    };
    private final LruCache<Integer,Boolean> missing=new LruCache<>(128);
    private CompanionAtlas atlas;
    private ThreadPoolExecutor worker;

    CompanionIcons(File work){this.work=work;}
    void item(ImageView target,int iconId){bind(target,iconId,false);}
    void spell(ImageView target,int iconId){bind(target,iconId,true);}

    private static Bitmap image(CompanionAtlas.Tile t){
        return t==null?null:Bitmap.createBitmap(t.pixels,t.width,t.height,Bitmap.Config.ARGB_8888);
    }

    /** For live slot matching, called from a worker and normalized to the default EQ icon size. */
    static Bitmap itemBitmap(File work,int iconId){
        Bitmap b=image(new CompanionAtlas(work).item(iconId));
        if(b==null||b.getWidth()==40&&b.getHeight()==40)return b;
        Bitmap scaled=Bitmap.createScaledBitmap(b,40,40,true);
        if(scaled!=b)b.recycle();
        return scaled;
    }

    private final class Binding implements View.OnAttachStateChangeListener {
        final WeakReference<ImageView> ref;
        final int key;
        Runnable task;
        Binding(ImageView target,int key){this.ref=new WeakReference<>(target);this.key=key;}

        void cancel(){
            if(worker!=null&&task!=null)worker.remove(task);
            task=null;
        }
        @Override public void onViewDetachedFromWindow(View target){cancel();}
        @Override public void onViewAttachedToWindow(View target){
            if(task!=null||pending.get(target)!=this)return;
            if(worker==null){
                atlas=new CompanionAtlas(work);
                worker=new ThreadPoolExecutor(1,1,10,TimeUnit.SECONDS,new ArrayBlockingQueue<>(128),
                    r->new Thread(r,"TRASC companion art"),new ThreadPoolExecutor.DiscardOldestPolicy());
                worker.allowCoreThreadTimeOut(true);
            }
            CompanionAtlas reader=atlas;
            task=new Runnable(){
                @Override public void run(){
                    Bitmap pixels=null;
                    if(ref.get()==null||Thread.currentThread().isInterrupted())return;
                    try{pixels=image(key<0?reader.spell(~key):reader.item(key));}
                    catch(RuntimeException ignore){ /* Missing or unsupported user art leaves the label intact. */ }
                    if(Thread.currentThread().isInterrupted())return;
                    Bitmap result=pixels;
                    main.post(()->{
                        ImageView v=ref.get();
                        if(task!=this||v==null||pending.get(v)!=Binding.this)return;
                        pending.remove(v);v.removeOnAttachStateChangeListener(Binding.this);
                        if(result==null)missing.put(key,true);
                        else{cache.put(key,result);display(v,result);}
                    });
                }
            };
            worker.execute(task);
        }
    }
    private static void display(ImageView target,Bitmap image){
        target.setImageBitmap(image);
        target.setVisibility(image==null?View.INVISIBLE:View.VISIBLE);
    }
    private void bind(ImageView target,int id,boolean spell){
        int key=spell?~id:id;
        Binding current=pending.get(target);
        if(current!=null&&current.key==key&&id>=0)return;
        clear(target);
        if(id<0||work==null||missing.get(key)!=null)return;
        Bitmap b=cache.get(key);
        if(b!=null){display(target,b);return;}
        Binding next=new Binding(target,key);
        pending.put(target,next);
        target.addOnAttachStateChangeListener(next);
        if(target.isAttachedToWindow())next.onViewAttachedToWindow(target);
    }
    void clear(ImageView target){
        Binding current=pending.remove(target);
        if(current!=null){
            current.cancel();
            target.removeOnAttachStateChangeListener(current);
        }
        display(target,null);
    }
    @Override public void close(){
        for(Map.Entry<ImageView,Binding> entry:pending.entrySet()){
            Binding binding=entry.getValue();
            binding.cancel();
            ImageView view=entry.getKey();
            if(view!=null)view.removeOnAttachStateChangeListener(binding);
        }
        pending.clear();
        if(worker!=null)worker.shutdownNow();
        worker=null;
        atlas=null;
        main.removeCallbacksAndMessages(null);
        cache.evictAll();missing.evictAll();
    }
}
