package io.github.russianranger.trasc;

import android.content.Context;
import android.graphics.drawable.ColorDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AbsListView;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.GridView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.Locale;
import java.util.function.Consumer;

/** Read-only character inventory. Only an explicit item handoff opens the live EQ workspace. */
final class CompanionBagsView extends LinearLayout {
    private enum Page { CARRIED, EQUIPPED, FIND }
    private final CompanionChrome skin;
    private final CompanionIcons icons;
    private final String profile;
    private final Consumer<JSONObject> openLive;
    private final Runnable refresh;
    private final LinearLayout nav, detail, keyboard;
    private final TextView heading, empty, title, description, launch;
    private final GridView grid;
    private final Adapter adapter;
    private final FrameLayout list;
    private final HashMap<Integer,JSONObject> items=new HashMap<>();
    private final HashMap<Integer,Integer> used=new HashMap<>();
    private final ArrayList<JSONObject> shown=new ArrayList<>();
    private String character="", revision="", query="", error="Reading saved inventory…";
    private Page page=Page.CARRIED;
    private int bag=-1, selection=-1, capacity;
    private boolean editing;
    private TextView queryText, matches;

    CompanionBagsView(Context c, CompanionGame game, CompanionOptions options, CompanionChrome skin,
                      File work, Consumer<JSONObject> openLive, Runnable refresh) {
        super(c);
        this.skin=skin;
        this.profile=game.profile;
        icons=work==null?null:new CompanionIcons(work);
        this.openLive=openLive;
        this.refresh=refresh;
        setOrientation(VERTICAL);
        setPadding(dp(4),dp(3),dp(4),dp(3));
        nav=row();
        addView(nav,new LayoutParams(-1,dp(39)));
        heading=skin.label("",13,false);
        heading.setTextColor(skin.accent);
        heading.setSingleLine();heading.setEllipsize(TextUtils.TruncateAt.END);
        heading.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);heading.setPadding(dp(3),0,dp(3),0);
        addView(heading,new LayoutParams(-1,dp(25)));

        grid=new GridView(c);
        grid.setNumColumns(GridView.AUTO_FIT);
        grid.setColumnWidth(dp(78));
        grid.setHorizontalSpacing(dp(4));grid.setVerticalSpacing(dp(4));
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setSelector(new ColorDrawable(0));grid.setFocusable(false);
        grid.setVerticalScrollBarEnabled(true);
        grid.setOnItemClickListener((p,v,position,id)->{
            if(position<0||position>=shown.size())return;
            JSONObject item=shown.get(position);
            if(item!=null&&item==v.getTag())select(item);
        });
        adapter=new Adapter();
        grid.setAdapter(adapter);
        list=new FrameLayout(c);
        list.addView(grid,new FrameLayout.LayoutParams(-1,-1));
        empty=skin.label(error,15,false);
        empty.setMaxLines(4);
        empty.setPadding(dp(12),0,dp(12),0);
        list.addView(empty,new FrameLayout.LayoutParams(-1,-1));
        addView(list,new LayoutParams(-1,0,1));

        detail=row();
        detail.setBackgroundColor(skin.dark?0xff192827:0xff27334c);
        LinearLayout labels=new LinearLayout(c);
        labels.setOrientation(VERTICAL);
        labels.setPadding(dp(6),dp(2),dp(4),dp(2));
        title=ellipsis(true,16);
        title.setTextColor(skin.ink);
        description=ellipsis(false,12);
        labels.addView(title,new LayoutParams(-1,0,1));
        labels.addView(description,new LayoutParams(-1,0,1));
        detail.addView(labels,new LayoutParams(0,-1,1));
        launch=skin.key("Show in EQ","Show selected item in EQ",false);
        launch.setOnClickListener(v->openSelected());
        detail.addView(launch,new LayoutParams(dp(103),-1));
        LayoutParams params=new LayoutParams(-1,dp(49));params.topMargin=dp(3);
        addView(detail,params);
        keyboard=new LinearLayout(c);
        keyboard.setOrientation(VERTICAL);
        addView(keyboard,new LayoutParams(-1,0,1));
        render(true);
    }

    private int dp(float n){return skin.dp(n);}
    private LinearLayout row(){
        LinearLayout l=new LinearLayout(getContext());l.setGravity(Gravity.CENTER_VERTICAL);return l;
    }
    private TextView ellipsis(boolean bold,float size) {
        TextView t=skin.label("",size,bold);
        t.setSingleLine();t.setEllipsize(TextUtils.TruncateAt.END);
        t.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);return t;
    }
    private TextView key(LinearLayout row,String label,String description,float weight,Runnable click) {
        TextView key=skin.key(label,description,false);
        key.setOnClickListener(v->click.run());
        LayoutParams p=new LayoutParams(0,-1,weight);
        if(row.getChildCount()>0)p.leftMargin=dp(3);
        row.addView(key,p);return key;
    }
    private static String name(JSONObject item){return item.optString("name","Unknown item");}
    private static int slot(JSONObject item){return item.optInt("slot",-1);}
    private static int index(JSONObject item){return item.optInt("index",-1);}
    private static boolean container(JSONObject item){
        return item!=null&&"carried".equals(item.optString("kind"))&&item.optInt("bag_slots")>0;
    }
    private static boolean same(JSONObject old,JSONObject next){
        return old!=null&&next!=null&&old.optInt("id")>0&&old.optInt("id")==next.optInt("id")
            &&old.optInt("parent",-1)==next.optInt("parent",-1)&&index(old)==index(next);
    }

    /** Update only for a changed snapshot. Never carry an item selection across characters or moves. */
    void update(JSONObject data) {
        if(data!=null&&!profile.equals(data.optString("profile")))data=null;
        String who=data!=null?data.optString("character"):"";
        JSONArray rows=data!=null&&!who.isEmpty()?data.optJSONArray("inventory"):null;
        String next=rows==null?"":data.optString("inventory_key");
        if(!next.isEmpty()&&character.equals(who)&&next.equals(revision)) {
            heading.setText(summary());
            return;
        }
        JSONObject oldBag=items.get(bag),oldChoice=items.get(selection);
        boolean reset=!who.equals(character)||rows==null;
        if(reset){
            bag=selection=-1;page=Page.CARRIED;query="";editing=false;
        }
        items.clear();used.clear();
        character=who;revision=next;
        setContentDescription(rows==null?"Saved inventory unavailable":"Saved inventory for "+who);
        if(rows==null) {
            error=data==null?"Waiting for the local server.":data.optString("panel_detail",
                    who.isEmpty()?"Enter the world to see your inventory.":"Waiting for saved inventory.");
        } else {
            error="";
            capacity=Math.max(1,Math.min(10,data.optInt("carried_capacity",profile.equals("takp")?8:10)));
            for(int i=0;i<Math.min(rows.length(),2048);i++) {
                JSONObject item=rows.optJSONObject(i);
                if(item==null||slot(item)<0||index(item)<0||item.optInt("id")<=0)continue;
                items.put(slot(item),item);
            }
            for(JSONObject item:items.values())if("bag".equals(item.optString("kind"))) {
                int parent=item.optInt("parent",-1);
                used.put(parent,used.getOrDefault(parent,0)+1);
            }
            if(!same(oldBag,items.get(bag))||!container(items.get(bag)))bag=-1;
            JSONObject choice=items.get(selection);
            if(!same(oldChoice,choice))selection=-1;
            else if("bag".equals(choice.optString("kind"))&&bag<0&&page!=Page.FIND)selection=-1;
        }
        render(reset);
    }

    private void go(Page next) {
        bag=selection=-1;page=next;editing=next==Page.FIND;render(true);
    }
    private void select(JSONObject item) {
        if(container(item)){
            bag=slot(item);selection=-1;render(true);return;
        }
        selection=selection==slot(item)?-1:slot(item);
        showDetail();adapter.notifyDataSetChanged();
    }
    private String location(JSONObject item) {
        switch(item.optString("kind")) {
            case "equipped":return item.optString("slot_label","Worn "+(index(item)+1));
            case "bag":
                JSONObject parent=items.get(item.optInt("parent",-1));
                return (parent==null?"Bag":name(parent))+" · "+(index(item)+1);
            default:return "Carried "+(index(item)+1);
        }
    }
    private String stats(JSONObject item) {
        String text="";
        int count=item.optInt("count",1),charges=item.optInt("charges");
        if(container(item))text=used.getOrDefault(slot(item),0)+" / "+item.optInt("bag_slots")+" slots";
        else if(item.optBoolean("stackable"))text="×"+count;
        else if(charges>0)text=charges+(charges==1?" charge":" charges");
        if(item.optInt("click_effect")>0) {
            text+=(text.isEmpty()?"":" · ")+(item.optBoolean("clickable",true)?"Click effect":"Equip to use");
            if(item.optInt("click_level")>0)text+=" · Lv "+item.optInt("click_level");
        }
        return text;
    }
    private JSONObject choice(){return items.get(selection>=0?selection:bag);}
    private void openSelected() {
        JSONObject item=choice();
        if(item==null||item!=launch.getTag())return;
        try {
            JSONObject copy=new JSONObject(item.toString()).put("character",character)
                    .put("profile",profile).put("inventory_key",revision);
            if("bag".equals(item.optString("kind"))) {
                JSONObject parent=items.get(item.optInt("parent",-1));
                if(!container(parent))return;
                copy.put("container_name",name(parent)).put("container_index",index(parent))
                    .put("container_slot",slot(parent)).put("container_icon",parent.optInt("icon",-1))
                    .put("container_slots",parent.optInt("bag_slots"));
            }
            openLive.accept(copy);
        } catch(JSONException ignored) { go(page); }
    }
    private void showDetail() {
        JSONObject item=choice();
        boolean show=item!=null&&!editing;
        detail.setVisibility(show?VISIBLE:GONE);
        launch.setTag(show?item:null);
        if(!show)return;
        title.setText(name(item));
        String stats=stats(item);
        String info=location(item)+(stats.isEmpty()?"":"  ·  "+stats);
        description.setText(info);
        description.setContentDescription(info);
        launch.setEnabled(!"bag".equals(item.optString("kind"))||container(items.get(item.optInt("parent",-1))));
    }

    private String summary(){
        if(!error.isEmpty())return character.isEmpty()?"Inventory":character;
        int count=0;
        for(JSONObject row:shown)if(row!=null)count++;
        String label=bag>=0?"Bag":page==Page.EQUIPPED?"Equipped":page==Page.FIND?"Matches":"Carried";
        String amount=count+((page==Page.CARRIED||bag>=0)?" / "+shown.size():"");
        return character+"   ·   Saved   ·   "+label+" "+amount;
    }
    private void render(boolean resetScroll) {
        if(editing&&error.isEmpty()){
            if(keyboard.getVisibility()!=VISIBLE||keyboard.getChildCount()==0)buildKeyboard();
            nav.setVisibility(GONE);heading.setVisibility(GONE);list.setVisibility(GONE);
            detail.setVisibility(GONE);keyboard.setVisibility(VISIBLE);updateSearch();return;
        }
        keyboard.setVisibility(GONE);
        nav.setVisibility(VISIBLE);heading.setVisibility(VISIBLE);list.setVisibility(VISIBLE);
        nav.removeAllViews();
        if(bag>=0){
            key(nav,"‹ Back","Leave bag",.9f,()->{bag=selection=-1;render(true);});
            TextView bagName=ellipsis(true,16);bagName.setText(name(items.get(bag)));bagName.setGravity(Gravity.CENTER);
            nav.addView(bagName,new LayoutParams(0,-1,2.1f));
        }else{
            key(nav,"Carried","Carried items",1,()->go(Page.CARRIED)).setSelected(page==Page.CARRIED);
            key(nav,"Equipped","Equipped items",1.1f,()->go(Page.EQUIPPED)).setSelected(page==Page.EQUIPPED);
            key(nav,page==Page.FIND&&!query.isEmpty()?query:"Find","Find items",.9f,()->go(Page.FIND))
                    .setSelected(page==Page.FIND);
        }
        key(nav,"Refresh","Refresh saved inventory",1,()->{
            heading.setText("Checking saved inventory…");refresh.run();
        });
        shown.clear();
        if(error.isEmpty()){
            if(bag>=0||page==Page.CARRIED){
                int size=bag<0?capacity:Math.min(200,items.get(bag).optInt("bag_slots"));
                for(int i=0;i<size;i++)shown.add(null);
                for(JSONObject item:items.values()){
                    boolean include=bag<0?"carried".equals(item.optString("kind")):
                            "bag".equals(item.optString("kind"))&&item.optInt("parent",-1)==bag;
                    if(include&&index(item)<size)shown.set(index(item),item);
                }
            }else{
                for(JSONObject item:items.values()){
                    if(page==Page.FIND?matches(item):"equipped".equals(item.optString("kind")))shown.add(item);
                }
                shown.sort(Comparator.comparingInt(CompanionBagsView::slot));
            }
        }
        heading.setText(summary());
        empty.setText(!error.isEmpty()?error:page==Page.FIND?"No matching items. Tap Find to edit.":"Nothing equipped.");
        empty.setVisibility(shown.isEmpty()?VISIBLE:GONE);
        showDetail();
        adapter.notifyDataSetChanged();
        if(resetScroll)grid.setSelection(0);
    }

    // A presentation cannot use the primary display's keyboard without taking focus from EQ.
    private void buildKeyboard(){
        keyboard.removeAllViews();
        LinearLayout input=row();
        keyboard.addView(input,new LayoutParams(-1,0,1));
        key(input,"Back","Close search",1,()->{editing=false;render(true);});
        queryText=ellipsis(true,17);queryText.setGravity(Gravity.CENTER);
        input.addView(queryText,new LayoutParams(0,-1,2.7f));
        key(input,"⌫","Erase letter",.8f,()->{if(!query.isEmpty())query=query.substring(0,query.length()-1);updateSearch();});
        for(String letters:new String[]{"QWERTYUIOP","ASDFGHJKL","ZXCVBNM"}) {
            LinearLayout keys=row();
            keyboard.addView(keys,new LayoutParams(-1,0,1));
            for(char c:letters.toCharArray())key(keys,""+c,"Type "+c,1,()->append(""+c));
        }
        LinearLayout actions=row();keyboard.addView(actions,new LayoutParams(-1,0,1));
        key(actions,"Clear","Clear search",1,()->{query="";updateSearch();});
        key(actions,"Space","Type space",1.3f,()->append(" "));
        matches=key(actions,"Results","Show search results",1.6f,()->{editing=false;render(true);});
    }
    private void append(String c){if(query.length()<20)query+=c;updateSearch();}
    private boolean matches(JSONObject item){return name(item).toUpperCase(Locale.ROOT).contains(query);}
    private void updateSearch(){
        queryText.setText(query.isEmpty()?"Find across all bags":query);
        int count=0;for(JSONObject i:items.values())if(matches(i))count++;
        matches.setText("Results · "+count);
    }

    private final class Adapter extends BaseAdapter {
        @Override public int getCount(){return shown.size();}
        @Override public Object getItem(int position){return shown.get(position);}
        @Override public long getItemId(int position){return position;}
        @Override public boolean areAllItemsEnabled(){return false;}
        @Override public boolean isEnabled(int position){return shown.get(position)!=null;}
        @Override public View getView(int position,View reuse,ViewGroup parent){
            Tile tile=reuse instanceof Tile?(Tile)reuse:new Tile();
            tile.bind(shown.get(position),position);
            return tile;
        }
    }

    private final class Tile extends FrameLayout {
        final TextView caption,initial,number,badge;
        final ImageView icon;
        Tile(){
            super(CompanionBagsView.this.getContext());
            setLayoutParams(new AbsListView.LayoutParams(-1,dp(82)));
            setBackground(skin.keyFrame());
            setPadding(dp(4),dp(4),dp(4),dp(4));
            initial=skin.label("",24,true);initial.setTextColor(skin.accent);
            addView(initial,new FrameLayout.LayoutParams(-1,dp(37),Gravity.TOP));
            icon=new ImageView(getContext()){
                @Override public void setVisibility(int visibility){
                    super.setVisibility(visibility);
                    initial.setVisibility(visibility==VISIBLE?INVISIBLE:VISIBLE);
                }
            };
            icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
            addView(icon,new FrameLayout.LayoutParams(dp(37),dp(37),Gravity.TOP|Gravity.CENTER_HORIZONTAL));
            caption=skin.label("",12,false);caption.setTextColor(skin.ink);
            caption.setMaxLines(2);caption.setEllipsize(TextUtils.TruncateAt.END);
            addView(caption,new FrameLayout.LayoutParams(-1,dp(34),Gravity.BOTTOM));
            number=skin.label("",10,false);
            addView(number,new FrameLayout.LayoutParams(-2,dp(15),Gravity.TOP|Gravity.START));
            badge=skin.label("",11,true);badge.setTextColor(0xffffdf93);
            badge.setBackgroundColor(0xe5141923);badge.setPadding(dp(2),0,dp(2),0);
            FrameLayout.LayoutParams anchor=new FrameLayout.LayoutParams(-2,dp(16),Gravity.TOP|Gravity.END);
            anchor.topMargin=dp(21);addView(badge,anchor);
        }
        void bind(JSONObject item,int position){
            setTag(item);
            boolean numbered=bag>=0||page==Page.CARRIED;
            number.setText(numbered?Integer.toString(position+1):"");
            if(icons!=null)icons.clear(icon);
            icon.setVisibility(INVISIBLE);
            setAlpha(item==null?.38f:1f);
            caption.setTextColor(skin.ink);setForeground(null);
            if(item==null){
                caption.setText("Empty");initial.setText("·");badge.setVisibility(GONE);
                setContentDescription("Empty slot "+(position+1));setActivated(false);return;
            }
            String name=name(item);
            caption.setText(name);
            initial.setText(name.isEmpty()?"?":name.substring(0,1).toUpperCase(Locale.ROOT));
            if(icons!=null&&item.optInt("icon",-1)>=0)icons.item(icon,item.optInt("icon"));
            String mark=container(item)?used.getOrDefault(slot(item),0)+"/"+item.optInt("bag_slots"):
                    item.optInt("count")>1?"×"+item.optInt("count"):item.optBoolean("clickable",item.optInt("click_effect")>0)?"Use":"";
            badge.setText(mark);badge.setVisibility(mark.isEmpty()?GONE:VISIBLE);
            setContentDescription(name+", "+location(item)+(mark.isEmpty()?"":", "+mark));
            boolean chosen=selection==slot(item);
            setActivated(chosen);
            caption.setTextColor(chosen?0xffffd477:skin.ink);
            setForeground(chosen?new ColorDrawable(0x22ffe1a2):null);
        }
    }

    @Override protected void onDetachedFromWindow(){
        if(icons!=null)icons.close();
        super.onDetachedFromWindow();
    }
}
