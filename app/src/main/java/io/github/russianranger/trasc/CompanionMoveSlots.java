package io.github.russianranger.trasc;

import org.json.JSONException;
import org.json.JSONObject;
import java.util.List;
import java.util.Map;

/** Server slot IDs from backend/companion_items.py, including holes absent from the saved rows. */
final class CompanionMoveSlots {
    private static final String[] EQUIPMENT={
            "Charm","Left ear","Head","Face","Right ear","Neck","Shoulders","Arms","Back","Left wrist",
            "Right wrist","Range","Hands","Primary","Secondary","Left finger","Right finger","Chest",
            "Legs","Feet","Waist","Power source","Ammo"
    };
    private final boolean mac;
    private final int first,base,stride;

    CompanionMoveSlots(String profile){
        mac="takp".equals(profile);
        first=mac?22:23;
        base=mac?250:4010;
        stride=mac?10:200;
    }

    int carriedCapacity(){return mac?8:10;}

    private int child(int parent,int index){
        return base+(parent-first)*stride+index;
    }

    private static JSONObject vacant(int slot, String kind,int index,int parent,String label){
        try{
            return new JSONObject().put("id",0).put("slot",slot).put("kind",kind)
                    .put("index",index).put("parent",parent).put("slot_label",label);
        }catch(JSONException impossible){throw new AssertionError(impossible);}
    }

    JSONObject empty(int parent,int index){
        if(parent==-1)return vacant(first+index,"carried",index,-1,"Pack "+(index+1));
        return vacant(child(parent,index),"bag",index,parent,"Pack "+(parent-first+1)+" · "+(index+1));
    }

    void equipment(List<JSONObject> shown,Map<Integer,JSONObject> items){
        for(int slot=mac?1:0;slot<first;slot++){
            JSONObject worn=items.get(slot);
            String label=mac&&slot==21?"Ammo":EQUIPMENT[slot];
            shown.add(worn!=null?worn:vacant(slot,"equipped",slot,-1,label));
        }
    }

    /** Reject a stale or malformed grid cell before it can become either endpoint. */
    boolean valid(JSONObject row,Map<Integer,JSONObject> items,int capacity){
        if(row==null)return false;
        int slot=row.optInt("slot",-1),parent=row.optInt("parent",-1),index=row.optInt("index",-1);
        if(index<0||slot<0||items.get(slot)!=(row.optInt("id")>0?row:null))return false;
        int limit=first+Math.min(capacity,mac?8:10);
        switch(row.optString("kind")){
            case "carried":return parent==-1&&slot==first+index&&slot<limit;
            case "equipped":return parent==-1&&slot==index&&slot>=(mac?1:0)&&slot<first;
            case "bag":
                JSONObject pack=items.get(parent);
                return parent>=first&&parent<limit&&pack!=null&&"carried".equals(pack.optString("kind"))
                        &&parent==first+pack.optInt("index",-1)&&index<Math.min(stride,pack.optInt("bag_slots"))
                        &&slot==child(parent,index);
            default:return false;
        }
    }
}
