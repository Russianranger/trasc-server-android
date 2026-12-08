package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** Verify actual Android crops, pointer destinations, mode switching and input interlocks. */
final class CompanionActionsTest {
    private final Instrumentation runner;
    private final Activity activity;
    private CompanionOptions options;
    private CompanionActionsView panel;
    private int captures, clicks, x, y, buttons, symbol, pageChanges;
    private boolean ready=true;
    private static final int COLOR=0xffb94820;

    private CompanionActionsTest(Instrumentation runner,Activity activity) {
        this.runner=runner;this.activity=activity;
    }
    static void run(Instrumentation runner,Activity activity)throws Exception{
        new CompanionActionsTest(runner,activity).run();
    }
    private <T>T ui(Callable<T> job)throws Exception{
        FutureTask<T> task=new FutureTask<>(job);runner.runOnMainSync(task);return task.get();
    }
    private void await(String message,BooleanSupplier predicate)throws Exception{
        long end=SystemClock.uptimeMillis()+5000;
        do {
            if(ui(predicate::getAsBoolean))return;
            SystemClock.sleep(40);
        }while(SystemClock.uptimeMillis()<end);
        throw new AssertionError(message);
    }
    private void require(boolean b,String detail){if(!b)throw new AssertionError(detail);}
    private View find(View root,String name){
        if(name.equals(root.getContentDescription()))return root;
        if(root instanceof ViewGroup){
            ViewGroup parent=(ViewGroup)root;
            for(int i=0;i<parent.getChildCount();i++){
                View found=find(parent.getChildAt(i),name);
                if(found!=null)return found;
            }
        }
        return null;
    }
    private View view(String name){return find(panel,name);}
    private void click(String name){
        View v=view(name);
        require(v!=null&&v.isEnabled()&&v.performClick(),"Unavailable "+name);
    }
    private static final String[] NAMES={"Minor Healing","Ward","Ember","Frost","Renewal","Gate","Root","Light"};
    // Fixture artwork belongs to the test framebuffer, never the installed launcher.
    private static void gems(Canvas c,Paint paint){
        int[] colors={0xff2cb286,0xff6587dc,0xffc75637,0xff409cbe,0xff76a346,0xff8761b7,0xff8e724c,0xffc29639};
        for(int i=0;i<12;i++){
            c.save();c.translate(1255,37+35*i);
            paint.setAntiAlias(true);paint.setColor(0xff8b89a6);
            c.drawCircle(0,0,16,paint);
            paint.setColor(0xff141525);c.drawCircle(0,0,14,paint);
            if(i<colors.length){
                paint.setColor(colors[i]);c.drawCircle(0,0,12,paint);
                paint.setColor(0xffffedd0);paint.setStrokeWidth(2);paint.setStrokeCap(Paint.Cap.ROUND);
                if(i==0||i==4){c.drawRect(-2,-8,2,8,paint);c.drawRect(-8,-2,8,2,paint);}
                else {
                    int points=i+2;
                    for(int j=0;j<points;j++){
                        c.drawLine(0,-8,3,-2,paint);c.drawLine(0,-8,-3,-2,paint);
                        c.rotate(360f/points);
                    }
                    c.drawCircle(0,0,2,paint);
                }
            }
            c.restore();
        }
    }
    private JSONArray spells()throws Exception{
        JSONArray list=new JSONArray();
        for(int i=0;i<NAMES.length;i++)list.put(new JSONObject().put("name",NAMES[i]).put("slot",i)
                .put("icon",i+3).put("id",i+200));
        return list;
    }
    private void preview()throws Exception{
        Bitmap pic=ui(()->{
            int w=900,h=640;
            panel.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY));
            panel.layout(0,0,w,h);
            Bitmap out=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
            panel.draw(new Canvas(out));
            return out;
        });
        try(FileOutputStream f=new FileOutputStream(new File(activity.getCacheDir(),"companion-spells.png"))){
            require(pic.compress(Bitmap.CompressFormat.PNG,100,f),"Screenshot");
        }finally{pic.recycle();}
    }
    private void create(){
        Configuration cfg=new Configuration(activity.getResources().getConfiguration());
        cfg.densityDpi=320;cfg.screenWidthDp=450;cfg.screenHeightDp=392;
        Context context=activity.createConfigurationContext(cfg);
        String world="test-actions";
        options=new CompanionOptions(context,world);
        clear();
        DisplayInput input=new DisplayInput(new DisplayInput.Sink(){
            public void key(int key,boolean down){symbol=down?key:0;}
            public void pointer(int px,int py,int mask){
                if(mask!=0&&buttons==0)clicks++;
                x=px;y=py;buttons=mask;
            }
        });
        input.size(1280,720);
        CompanionGame game=new CompanionGame(world,input){
            boolean ready(){return ready;}
            int width(){return 1280;}
            int height(){return 720;}
            void capture(Bitmap image,Consumer<Boolean> out){
                captures++;
                Canvas c=new Canvas(image);c.drawColor(0xff23273c);
                Paint paint=new Paint();
                paint.setColor(COLOR);c.drawRect(11,412,48,447,paint);
                gems(c,paint);
                out.accept(true);
            }
        };
        panel=new CompanionActionsView(context,game,options,new CompanionChrome(context,true),null);
        panel.setPageChanged(()->pageChanges++);
        activity.addContentView(panel,new FrameLayout.LayoutParams(900,640));
    }
    private void clear(){
        android.content.SharedPreferences.Editor editor=options.store.edit();
        for(String k:options.store.getAll().keySet())if(k.startsWith(options.prefix))editor.remove(k);
        editor.apply();
    }
    private void run()throws Exception{
        try{
            ui(()->{create();return null;});
            await("Hotbar never populated",()->view("Bar 1 slot 1")!=null&&view("Bar 1 slot 1").getWidth()>0);
            ui(()->{
                View tile=view("Bar 1 slot 1");
                Bitmap pic=Bitmap.createBitmap(tile.getWidth(),tile.getHeight(),Bitmap.Config.ARGB_8888);
                try{
                    tile.draw(new Canvas(pic));
                    require(pic.getPixel(pic.getWidth()/2,pic.getHeight()/2)==COLOR,"Wrong on-screen hotbar crop");
                }finally{pic.recycle();}
                click("Bar 1 slot 1");require(clicks==0,"Suggested layout sent an unconfirmed click");
                click("Enable taps");click("Bar 1 slot 1");
                require(clicks==1&&x==29&&y==429&&buttons==1,"First bar click mismatch");
                ready=false;click("Bar 1 slot 2");require(clicks==1,"Click while disconnected");
                ready=true;click("Bar 2");require(buttons==0,"Sticky button after switching");
                return null;
            });
            await("Bar 2 not visible",()->view("Bar 2 slot 12")!=null);
            ui(()->{
                click("Bar 2 slot 12");require(clicks==1,"Bar 1 permission leaked to bar 2");
                click("Enable taps");click("Bar 2 slot 12");
                require(clicks==2&&x==480&&y==485,"Second bar click mismatch");
                click("Align visible slots");click("Change slot count");click("Change grid shape");
                click("Save alignment");return null;
            });
            await("New layout not applied",()->view("Bar 2 slot 11")!=null);
            ui(()->{
                require(view("Bar 2 slot 12")==null,"Unwanted twelfth slot");
                click("Bar 2 slot 11");require(clicks==2,"Changed alignment sent an unconfirmed click");
                click("Spells");require(panel.activeSpells(),"Spell data not requested");
                panel.update(new JSONObject().put("profile","test-actions").put("spells",
                        spells()));
                return null;
            });
            await("Spell decoration missing",()->view("Spells slot 1, Minor Healing")!=null);
            preview();
            int paused=ui(()->{
                click("Enable taps");click("Spells slot 1, Minor Healing");
                require(clicks==3&&x==1255&&y==37,"Gem did not use its own live position");
                panel.update(null);require(view("Spells slot 1, Minor Healing")==null,"Old character leaked");
                click("Custom keys");click("Slot 1, 1");
                require(symbol=='1'&&!panel.activeSpells()&&pageChanges>=4,"Custom key mode unavailable");
                return captures;
            });
            SystemClock.sleep(420);
            ui(()->{
                require(captures==paused&&symbol==0,"A key or frame loop survived under custom keys");
                click("Bar 1");return null;
            });
            await("Lost calibrated bar",()->view("Disable taps")!=null&&view("Bar 1 slot 1")!=null);
        }finally{
            ui(()->{
                if(panel!=null&&panel.getParent()!=null)((ViewGroup)panel.getParent()).removeView(panel);
                if(options!=null)clear();
                return null;
            });
        }
    }
}
