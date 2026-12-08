package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import android.view.ViewGroup;
import android.widget.GridView;
import java.util.concurrent.FutureTask;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** Synthetic EQ inventory, no client files or database. Exercise real Android controls. */
final class CompanionBagsTest {
    private static final String WORLD="bags-test";
    private CompanionBagsView panel;
    private JSONObject chosen;
    private int refreshes;

    static void run(Instrumentation runner, Activity host)throws Exception{
        FutureTask<Void> test=new FutureTask<>(()->{new CompanionBagsTest().exercise(host);return null;});
        runner.runOnMainSync(test);
        test.get();
    }
    private static JSONObject item(int slot,String kind,int index,int id,String name)throws Exception {
        return new JSONObject().put("slot",slot).put("kind",kind).put("index",index)
                .put("id",id).put("name",name).put("parent",-1).put("count",1);
    }
    private static JSONObject snapshot()throws Exception{
        JSONArray rows=new JSONArray()
                .put(item(23,"carried",0,83,"Backpack").put("bag_slots",8))
                .put(item(4011,"bag",1,84,"Silk Thread").put("parent",23).put("count",16).put("stackable",true))
                .put(item(25,"carried",2,85,"Lightstone").put("click_effect",345))
                .put(item(13,"equipped",13,86,"Torch").put("slot_label","Primary"));
        return new JSONObject().put("character","Soriel").put("profile",WORLD)
                .put("carried_capacity",10).put("inventory_key","first").put("inventory",rows);
    }
    private static View find(View v,String label) {
        if(label==null&&v instanceof GridView)return v;
        if(label!=null&&label.equals(v.getContentDescription()))return v;
        if(v instanceof ViewGroup) {
            ViewGroup g=(ViewGroup)v;
            for(int i=0;i<g.getChildCount();i++) {
                View match=find(g.getChildAt(i),label);
                if(match!=null)return match;
            }
        }
        return null;
    }
    private void tap(String label){
        View button=find(panel,label);
        if(button==null||!button.performClick())throw new AssertionError("Missing "+label);
    }
    private GridView grid(int count) {
        GridView grid=(GridView)find(panel,null);
        if(grid==null||grid.getAdapter().getCount()!=count)
            throw new AssertionError("Expected "+count+" inventory slots");
        return grid;
    }
    private void select(int count,int index,String name){
        GridView grid=grid(count);
        View tile=grid.getAdapter().getView(index,null,grid);
        if(!tile.getContentDescription().toString().contains(name)||!grid.getAdapter().isEnabled(index))
            throw new AssertionError("Inventory order or count changed for "+name);
        if(!grid.performItemClick(tile,index,index))throw new AssertionError("Cannot select "+name);
    }
    private void draw(Activity host,int width,int height){
        float scale=host.getResources().getDisplayMetrics().density;
        int w=Math.round(scale*width),h=Math.round(scale*height);
        panel.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                      View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY));
        panel.layout(0,0,w,h);
        Bitmap b=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
        try{panel.draw(new Canvas(b));}finally{b.recycle();}
    }
    private void exercise(Activity host)throws Exception {
        DisplayInput input=new DisplayInput(new DisplayInput.Sink(){
            public void key(int code,boolean down){throw new AssertionError("Inventory sent a key");}
            public void pointer(int x,int y,int buttons){throw new AssertionError("Inventory clicked in EQ");}
        });
        CompanionGame game=new CompanionGame(WORLD,input){
            boolean ready(){return true;}
            int width(){return 1280;}
            int height(){return 720;}
            void capture(Bitmap b,Consumer<Boolean> done){throw new AssertionError("Unexpected screen capture");}
        };
        for(boolean dark:new boolean[]{false,true}){
            chosen=null;
            panel=new CompanionBagsView(host,game,new CompanionOptions(host,WORLD),
                    new CompanionChrome(host,dark),null,item->chosen=item,()->refreshes++);
            JSONObject data=snapshot();panel.update(data);
            draw(host,430,280);
            if(grid(10).getAdapter().isEnabled(1))throw new AssertionError("Empty slot enabled");
            select(10,0,"Backpack");
            select(8,1,"×16");
            draw(host,345,210);
            if(chosen!=null)throw new AssertionError("Browsing triggered live handoff");
            panel.update(data);
            tap("Show selected item in EQ");
            if(chosen==null||chosen.getInt("slot")!=4011||!chosen.getString("container_name").equals("Backpack")
                    ||chosen.getInt("container_index")!=0||!chosen.getString("character").equals("Soriel"))
                throw new AssertionError("Missing bag mapping");
            if(data.getJSONArray("inventory").getJSONObject(1).has("container_name"))
                throw new AssertionError("View modified the backend snapshot");
            chosen=null;tap("Leave bag");tap("Equipped items");select(1,0,"Primary");
            tap("Show selected item in EQ");
            if(chosen.getInt("slot")!=13)throw new AssertionError("Wrong equipment item");
            chosen=null;tap("Find items");tap("Type S");tap("Type I");
            draw(host,430,250);tap("Show search results");select(1,0,"Silk Thread");
            tap("Refresh saved inventory");
            data.getJSONArray("inventory").remove(1);
            panel.update(data.put("inventory_key","second"));
            grid(0);tap("Show selected item in EQ");
            if(chosen!=null)throw new AssertionError("Selected a removed item");
            tap("Carried items");select(10,2,"Lightstone");
            panel.update(snapshot().put("character","Another").put("inventory_key","second"));
            tap("Show selected item in EQ");
            if(chosen!=null)throw new AssertionError("Selected a previous character's item");
            panel.update(snapshot().put("profile","other"));
            grid(0);panel.update(null);grid(0);
        }
        if(refreshes!=2)throw new AssertionError("Refresh callback");
    }
}
