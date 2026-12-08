package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.*;
import android.os.SystemClock;
import android.view.*;
import android.widget.FrameLayout;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.function.Consumer;

/** Open a synthetic quantity window far outside the crop in response to a real touch. */
final class CompanionFocusTest {
    private CompanionMirror mirror;
    private String hint="";
    private int presses;
    private boolean dialog;
    private final Instrumentation runner;
    private final Activity host;

    static void run(Instrumentation runner,Activity activity)throws Exception{
        new CompanionFocusTest(runner,activity).run();
    }
    private CompanionFocusTest(Instrumentation i,Activity a){runner=i;host=a;}
    private <T> T ui(Callable<T> action)throws Exception{
        FutureTask<T> task=new FutureTask<>(action);runner.runOnMainSync(task);return task.get();
    }
    private void waitFor(Callable<Boolean> ok)throws Exception{
        long until=SystemClock.uptimeMillis()+5000;
        while(SystemClock.uptimeMillis()<until){
            if(ui(ok))return;
            SystemClock.sleep(50);
        }
        throw new AssertionError("Timed out waiting for inventory window, "+hint);
    }
    private void tap(float x,float y){
        long now=SystemClock.uptimeMillis();
        for(int action:new int[]{MotionEvent.ACTION_DOWN,MotionEvent.ACTION_UP}){
            MotionEvent event=MotionEvent.obtain(now,now,action,x,y,0);
            mirror.dispatchTouchEvent(event);event.recycle();
        }
    }
    private int center(){
        Bitmap preview=Bitmap.createBitmap(400,240,Bitmap.Config.ARGB_8888);
        try{mirror.draw(new Canvas(preview));return preview.getPixel(200,120);}
        finally{preview.recycle();}
    }
    private void run()throws Exception{
        try{
            ui(()->{
                DisplayInput input=new DisplayInput(new DisplayInput.Sink(){
                    public void key(int sym,boolean down){}
                    public void pointer(int x,int y,int buttons){
                        if(buttons!=0){presses++;dialog=true;}
                    }
                });
                input.size(800,480);
                CompanionGame game=new CompanionGame("focus-test",input){
                    int width(){return 800;}
                    int height(){return 480;}
                    boolean ready(){return true;}
                    void capture(Bitmap image,Consumer<Boolean> callback){
                        image.eraseColor(0xff234654);
                        if(dialog){
                            Paint p=new Paint();p.setColor(0xfffbca39);
                            new Canvas(image).drawRect(615,10,765,100,p);
                        }
                        callback.accept(true);
                    }
                };
                mirror=new CompanionMirror(host,game,"popups");mirror.inventoryMode(value->hint=value);
                host.addContentView(mirror,new FrameLayout.LayoutParams(400,240));
                return null;
            });
            waitFor(()->mirror.hasFrame());
            ui(()->{
                mirror.chooseArea();tap(40,147);
                if(presses!=0)throw new AssertionError("Focus leaked an EQ click");
                tap(200,120);
                if(presses!=1)throw new AssertionError("Expected only a single item click");
                return null;
            });
            waitFor(()->hint.startsWith("Window in view")&&center()==0xfffbca39);
            ui(()->{
                if(!mirror.restoreCrop()||center()!=0xff234654||presses!=1)
                    throw new AssertionError("Cannot return to bag without a second click");
                return null;
            });
        }finally{
            ui(()->{
                if(mirror!=null&&mirror.getParent() instanceof ViewGroup)((ViewGroup)mirror.getParent()).removeView(mirror);
                return null;
            });
        }
    }
}
