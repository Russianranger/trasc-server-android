package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.res.Configuration;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.GridView;
import java.io.File;
import java.io.FileOutputStream;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** Render real layouts against synthetic character and zone samples, never an installed world. */
final class CompanionPanelTest {
    private final Instrumentation runner;
    private final Activity activity;
    private CompanionOptions options;
    private CompanionView panel;
    private int pressed=-1, reads;
    private static final String WORLD="panel-test";

    static void run(Instrumentation runner, Activity activity) throws Exception {
        new CompanionPanelTest(runner,activity).run();
    }
    CompanionPanelTest(Instrumentation i,Activity a){runner=i;activity=a;}
    private <T> T ui(Callable<T> task) throws Exception {
        FutureTask<T> f=new FutureTask<>(task);runner.runOnMainSync(f);return f.get();
    }
    private static View find(View root,String description) {
        if(description.contentEquals(root.getContentDescription()==null?"":root.getContentDescription()))return root;
        if(root instanceof ViewGroup){
            ViewGroup g=(ViewGroup)root;
            for(int i=0;i<g.getChildCount();i++){
                View result=find(g.getChildAt(i),description);if(result!=null)return result;
            }
        }
        return null;
    }
    private void touch(String name){
        View v=find(panel,name);
        if(v==null||!v.performClick())throw new AssertionError("Missing control "+name);
    }
    private void waitFor(String label) throws Exception {
        long end=SystemClock.uptimeMillis()+4000;
        do {
            if(ui(()->find(panel,label)!=null))return;
            SystemClock.sleep(50);
        }while(SystemClock.uptimeMillis()<end);
        throw new AssertionError("Missing "+label);
    }
    private JSONObject sample(String page,String known) throws Exception {
        reads++;
        JSONObject obj=new JSONObject().put("profile",WORLD).put("character","Soriel").put("level",42)
                .put("class_id",13).put("zone","qeynos").put("zone_name","South Qeynos")
                .put("position_source","loc").put("age_seconds",4).put("x",11).put("y",-10)
                .put("z",2).put("heading",96).put("map_key","one");
        if("map".equals(page)&&!"one".equals(known)){
            JSONArray lines=new JSONArray();
            for(int[] r:new int[][]{{-110,-65,110,65},{-100,-55,-50,0},{-100,15,-50,55},{-35,-55,5,-25},{20,-55,100,-25},{12,5,55,55},{70,-10,100,55}}){
                int[] x={r[0],r[2],r[2],r[0]},y={r[1],r[1],r[3],r[3]};
                for(int i=0;i<4;i++)lines.put(new JSONArray().put(x[i]).put(y[i]).put(0).put(x[(i+1)%4])
                        .put(y[(i+1)%4]).put(0).put(0).put(0).put(0));
            }
            obj.put("map",new JSONObject().put("lines",lines).put("labels",
                    new JSONArray("[[-75,-30,0,\"Docks\"],[60,-40,0,\"Gate\"]]")).put("key","one"));
        }
        if("inventory".equals(page)){
            JSONArray items=new JSONArray();
            String[] names={"Backpack","Cloth robe","Silk swatch","Water flask","Ration","Bandages"};
            for(int i=0;i<names.length;i++)items.put(new JSONObject().put("kind","carried")
                    .put("slot",23+i).put("index",i).put("id",i+100).put("name",names[i])
                    .put("parent",-1).put("bag_slots",i==0?8:0).put("stackable",i>=3)
                    .put("count",i<3?1:7+i).put("slot_label","Carried "+(i+1)));
            obj.put("inventory",items).put("carried_capacity",10).put("inventory_key","sample")
                    .put("move_supported",true).put("move_session","test-session");
        }
        return obj;
    }
    private void create(boolean dark) {
        Configuration config=new Configuration(activity.getResources().getConfiguration());
        config.densityDpi=320;config.screenWidthDp=450;config.screenHeightDp=392;
        Context context=activity.createConfigurationContext(config);
        options=new CompanionOptions(context,WORLD);
        options.store.edit().putString(options.prefix+"start","class").putBoolean(options.prefix+"dark",dark)
               .putString(options.prefix+"key0","F2").putString(options.prefix+"label0","Assist").apply();
        DisplayInput input=new DisplayInput(new DisplayInput.Sink(){
            public void key(int symbol,boolean down){pressed=down?symbol:0;}
            public void pointer(int x,int y,int buttons){}
        });
        CompanionGame game=new CompanionGame(WORLD,input){
            boolean ready(){return true;}
            int width(){return 1280;}
            int height(){return 720;}
            void capture(Bitmap image,Consumer<Boolean> out){out.accept(false);}
        };
        panel=new CompanionView(context,game,options,null,this::sample,()->false);
        activity.addContentView(panel,new FrameLayout.LayoutParams(900,784));
    }
    private void screenshot(String name) throws Exception {
        Bitmap image=ui(()->{
            int w=900,h=784;
            panel.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY));
            panel.layout(0,0,w,h);
            Bitmap b=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
            panel.draw(new Canvas(b));return b;
        });
        try(FileOutputStream f=new FileOutputStream(new File(activity.getCacheDir(),"companion-"+name+".png"))){
            if(!image.compress(Bitmap.CompressFormat.PNG,100,f))throw new AssertionError("No panel image");
        }finally{image.recycle();}
    }
    private void remove(){
        if(panel!=null&&panel.getParent()!=null)((ViewGroup)panel.getParent()).removeView(panel);
        panel=null;
    }
    private void run() throws Exception {
        try{
            for(boolean dark:new boolean[]{false,true}){
                ui(()->{create(dark);return null;});
                waitFor("Magician class icon");
                screenshot(dark?"dark":"classic");
                if(dark){
                    ui(()->{touch("Map");return null;});
                    waitFor("South Qeynos, Y -10   X 11   Z 2, /loc · 4s ago");
                    screenshot("map");
                    ui(()->{
                        touch("Show the live game and map controls");
                        touch("Return to the zone chart");
                        touch("Inventory");return null;
                    });
                    waitFor("Saved inventory for Soriel");
                    screenshot("bags");
                    ui(()->{
                        touch("Move items");
                        CompanionBagsView bags=(CompanionBagsView)find(panel,"Saved inventory for Soriel");
                        GridView grid=CompanionMoveTest.grid(bags);
                        CompanionMoveTest.choose(grid,3,"Water flask");
                        return null;
                    });
                    screenshot("move");
                    ui(()->{
                        touch("Toggle the EQ inventory with I");
                        if(pressed!='i')throw new AssertionError("Inventory key");
                        touch("Hotkeys");touch("Custom keys");touch("Slot 1, F2, Assist");
                        if(pressed!=DisplayInput.symbol("F2"))throw new AssertionError("Custom binding");
                        if(!"hotkeys".equals(options.read("last","")))throw new AssertionError("Last page");
                        return null;
                    });
                    screenshot("keys");
                }
                ui(()->{remove();return null;});
            }
            if(pressed!=0||reads<3)throw new AssertionError("Companion lifecycle");
        }finally{
            ui(()->{
                remove();
                if(options!=null){
                    android.content.SharedPreferences.Editor edit=options.store.edit();
                    for(String k:options.store.getAll().keySet())if(k.startsWith(options.prefix))edit.remove(k);
                    edit.apply();
                }
                return null;
            });
        }
    }
}
