package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.view.View;
import android.view.ViewGroup;
import android.widget.GridView;
import android.widget.TextView;
import java.util.concurrent.FutureTask;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** Exercise actual tile taps, routing and stale responses without touching a running world. */
final class CompanionMoveTest {
    private CompanionBagsView panel;
    private GridView grid;
    private JSONObject request;
    private Consumer<String> complete;
    private int refreshes;

    static void run(Instrumentation runner,Activity host)throws Exception {
        FutureTask<Void> test=new FutureTask<>(()->{
            for(boolean dark:new boolean[]{false,true})new CompanionMoveTest().exercise(host,dark);
            return null;
        });
        runner.runOnMainSync(test);
        test.get();
    }

    static GridView grid(View root){
        if(root instanceof GridView)return (GridView)root;
        if(root instanceof ViewGroup){
            ViewGroup group=(ViewGroup)root;
            for(int i=0;i<group.getChildCount();i++){
                GridView match=grid(group.getChildAt(i));
                if(match!=null)return match;
            }
        }
        return null;
    }

    private static View find(View view,String label){
        if(label.equals(view.getContentDescription())||
                view instanceof TextView&&label.contentEquals(((TextView)view).getText()))return view;
        if(view instanceof ViewGroup){
            ViewGroup group=(ViewGroup)view;
            for(int i=0;i<group.getChildCount();i++){
                View match=find(group.getChildAt(i),label);
                if(match!=null)return match;
            }
        }
        return null;
    }

    private void tap(String name){
        View v=find(panel,name);
        if(v==null||!v.isEnabled()||!v.performClick())throw new AssertionError("Missing "+name);
    }

    static void choose(GridView grid,int position,String name){
        View tile=grid.getAdapter().getView(position,null,grid);
        if(!grid.getAdapter().isEnabled(position)||!tile.getContentDescription().toString().contains(name)
                ||!grid.performItemClick(tile,position,position))throw new AssertionError("Cannot choose "+name);
    }

    private static JSONObject item(String kind,int slot,int index,int id,String name)throws Exception {
        return new JSONObject().put("kind",kind).put("slot",slot).put("index",index).put("parent",-1)
                .put("id",id).put("name",name).put("count",1);
    }

    private static JSONObject sample()throws Exception {
        JSONArray items=new JSONArray()
                .put(item("carried",23,0,100,"Backpack").put("bag_slots",8))
                .put(item("carried",24,1,101,"Satchel").put("bag_slots",12))
                .put(item("carried",25,2,102,"Water").put("stackable",true).put("count",17))
                .put(item("carried",26,3,102,"Water").put("stackable",true).put("count",3))
                .put(item("carried",27,4,103,"Robe"))
                .put(item("bag",4011,1,104,"Rations").put("stackable",true).put("count",11).put("parent",23))
                .put(item("equipped",13,13,105,"Torch").put("slot_label","Primary"));
        return new JSONObject().put("inventory",items).put("profile","custom").put("character","Soriel")
                .put("inventory_key","v1").put("carried_capacity",10).put("move_supported",true)
                .put("move_session","active");
    }

    private void noSend(){
        if(request!=null)throw new AssertionError("Unexpected inventory command");
    }

    private void result(int from,int to,int sourceCount,int destinationId)throws Exception {
        if(request==null||request.getInt("from_slot")!=from||request.getInt("to_slot")!=to
                ||request.getJSONObject("source").getInt("count")!=sourceCount
                ||request.getJSONObject("destination").getInt("id")!=destinationId
                ||request.getJSONObject("source").getInt("slot")!=from
                ||request.getJSONObject("destination").getInt("slot")!=to
                ||!request.getString("move_session").equals("active")
                ||!request.getString("inventory_key").equals("v1")
                ||!request.getString("character").equals("Soriel")||!request.getString("profile").equals("custom")
                ||request.has("quantity")||request.has("count")||request.has("split"))
            throw new AssertionError("Incorrect move "+from+" to "+to);
        if(grid.getAdapter().isEnabled(0))throw new AssertionError("Grid active during move");
        request=null;
        int before=refreshes;
        complete.accept("Updated");complete.accept("Duplicate");
        if(refreshes!=before+1||find(panel,"Updated")==null)throw new AssertionError("Result not applied once");
    }

    private void exercise(Activity host,boolean dark)throws Exception {
        DisplayInput input=new DisplayInput(new DisplayInput.Sink(){
            public void key(int code,boolean down){throw new AssertionError("Sent an unexpected key");}
            public void pointer(int x,int y,int buttons){throw new AssertionError("Clicked the game window");}
        });
        CompanionGame game=new CompanionGame("custom",input){
            boolean ready(){return true;}
            int width(){return 1280;}
            int height(){return 720;}
            void capture(Bitmap b,Consumer<Boolean> done){throw new AssertionError("Requested a frame");}
        };
        panel=new CompanionBagsView(host,game,new CompanionOptions(host,"move-test"),
                new CompanionChrome(host,dark),null,item->{throw new AssertionError("Opened Live EQ");},
                ()->refreshes++);
        panel.setMover((command,done)->{
            if(request!=null)throw new AssertionError("Duplicate move");
            request=command;complete=done;
        });
        grid=grid(panel);
        panel.update(sample().put("move_supported",false));
        if(find(panel,"Move items")!=null)throw new AssertionError("Unsupported move");
        panel.update(sample().put("move_detail","Install the adapter"));
        tap("Move items");
        if(find(panel,"Install the adapter")==null)throw new AssertionError("Setup guidance");
        panel.update(sample().put("move_session",""));tap("Move items");
        if(find(panel,"Exit move mode")!=null)throw new AssertionError("Enabled without session");
        panel.update(sample());tap("Move items");
        if(grid.getAdapter().isEnabled(5))throw new AssertionError("Empty source");
        choose(grid,2,"×17");choose(grid,2,"Water");noSend();
        choose(grid,2,"Water");panel.update(sample());choose(grid,9,"Empty slot 10");
        result(25,32,17,0);
        choose(grid,2,"Water");choose(grid,3,"×3");result(25,26,17,102);
        choose(grid,4,"Robe");choose(grid,3,"Water");result(27,26,1,102);
        choose(grid,0,"Backpack");choose(grid,1,"Satchel");result(23,24,1,101);

        // A closed pack tile is an item. Opening its contents has a separate navigation action.
        tap("Open a bag without moving it");choose(grid,0,"Backpack");choose(grid,1,"×11");
        tap("Open a bag without moving it");choose(grid,1,"Satchel");choose(grid,11,"Empty slot 12");
        result(4011,4221,11,0);
        tap("Leave bag");choose(grid,0,"Backpack");
        tap("Open a bag without moving it");choose(grid,0,"Backpack");choose(grid,2,"Empty slot 3");
        noSend();tap("Leave bag");choose(grid,0,"Backpack");noSend();
        choose(grid,4,"Robe");tap("Equipped items");choose(grid,17,"Chest");result(27,17,1,0);
        choose(grid,13,"Torch");tap("Carried items");choose(grid,4,"Robe");result(13,27,1,103);

        // Old tile handles, pending callbacks and changed inventory must never carry a command forward.
        choose(grid,2,"Water");
        View oldTile=grid.getAdapter().getView(5,null,grid);
        panel.update(sample().put("inventory_key","v2"));
        choose(grid,4,"Robe");grid.performItemClick(oldTile,5,5);noSend();
        tap("Exit move mode");
        if(grid.getAdapter().isEnabled(5))throw new AssertionError("Move survived Done");
        panel.update(sample());tap("Move items");choose(grid,2,"Water");
        panel.update(sample().put("move_session","zone-two"));
        if(find(panel,"Exit move mode")!=null)throw new AssertionError("Move survived zoning");
        panel.update(sample());tap("Move items");choose(grid,2,"Water");choose(grid,9,"Empty");
        int previous=refreshes;
        panel.update(sample().put("character","Other"));
        complete.accept("Old character");
        if(refreshes!=previous||find(panel,"Old character")!=null)throw new AssertionError("Stale move result");
        panel.update(null);
        if(find(panel,"Move items")!=null)throw new AssertionError("Move after logout");
    }
}
