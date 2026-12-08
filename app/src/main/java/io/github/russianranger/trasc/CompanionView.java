package io.github.russianranger.trasc;

import android.content.Context;
import android.graphics.Typeface;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import org.json.JSONObject;
import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Touch panel on the presentation display. No synthetic character or offline inventory. */
final class CompanionView extends FrameLayout {
    interface Data {
        JSONObject read(boolean map,String knownMap) throws Exception;
    }
    interface Locate { boolean request(); }
    private final CompanionOptions options;
    private final CompanionChrome skin;
    private final CompanionGame game;
    private final File work;
    private final Data source;
    private final Locate locate;
    private final TextView[] tabs=new TextView[4];
    private final FrameLayout body;
    private final TextView notice;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Runnable clearNotice=()->hideNotice();
    private final Runnable refresh=this::read;
    private ExecutorService worker;
    private int page=-1,generation;
    private boolean liveMap;
    private CompanionMapView map;
    private CompanionEmblem emblem;
    private TextView hero,subtitle;
    private CompanionMirror mirror;

    CompanionView(Context c,CompanionGame game,CompanionOptions options,File work,Data source,Locate locate) {
        super(c);
        this.game=game;this.options=options;this.work=work;this.source=source;this.locate=locate;
        skin=new CompanionChrome(c,options.dark());
        setBackground(skin.frame());
        int edge=skin.dp(6);
        setPadding(edge,edge,edge,edge);
        LinearLayout layout=column();
        addView(layout,new LayoutParams(-1,-1));
        LinearLayout nav=bar();
        layout.addView(nav,new LinearLayout.LayoutParams(-1,skin.dp(48)));
        for(int i=0;i<tabs.length;i++){
            int index=i;
            String name=CompanionOptions.TITLES[i];
            tabs[i]=skin.key(name,i==2?"Class icon":name,true);
            tabs[i].setOnClickListener(v->select(index,true));
            cell(nav,tabs[i],i==1?1.22f:i==0?.80f:1f);
        }
        body=new FrameLayout(c);
        body.setBackgroundColor(skin.dark?0xff0c1719:0xff171b28);
        LinearLayout.LayoutParams fill=new LinearLayout.LayoutParams(-1,0,1);
        fill.topMargin=skin.dp(4);
        layout.addView(body,fill);
        notice=skin.label("",13,false);notice.setVisibility(GONE);notice.setMaxLines(3);
        notice.setPadding(edge,edge,edge,edge);notice.setBackgroundColor(0xf40b161a);
        notice.setTextColor(0xffffefc7);
        addView(notice,new LayoutParams(-1,-2,Gravity.CENTER));
        select(options.startPage(),false);
    }
    private LinearLayout column(){
        LinearLayout l=new LinearLayout(getContext());l.setOrientation(LinearLayout.VERTICAL);return l;
    }
    private LinearLayout bar(){
        LinearLayout l=new LinearLayout(getContext());
        l.setGravity(Gravity.CENTER);return l;
    }
    private void cell(LinearLayout l,View v,float weight){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,-1,weight);
        if(l.getChildCount()>0)p.leftMargin=skin.dp(3);
        l.addView(v,p);
    }
    private LinearLayout footer(LinearLayout layout){
        LinearLayout row=bar();
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,skin.dp(44));
        p.topMargin=skin.dp(3);layout.addView(row,p);return row;
    }
    private TextView action(LinearLayout l,String name,String description,float weight,Runnable fn){
        TextView key=skin.key(name,description,false);key.setOnClickListener(v->fn.run());cell(l,key,weight);
        return key;
    }
    private void flash(String message){
        notice.setText(message);notice.setVisibility(VISIBLE);
        main.removeCallbacks(clearNotice);main.postDelayed(clearNotice,2700);
    }
    private void hideNotice(){notice.setVisibility(GONE);}
    private boolean send(String key){
        if(game.tap(key))return true;
        flash("Return to the game and close any open launcher controls.");return false;
    }

    private void select(int index,boolean remember) {
        if(index==page&&!liveMap)return;
        if(remember)options.remember(index);
        page=index;liveMap=false;
        for(int i=0;i<tabs.length;i++){
            tabs[i].setSelected(i==index);
            tabs[i].setTextColor(i==index?0xffffe5a1:skin.ink);
        }
        showPage();
    }
    private void showPage(){
        generation++;
        main.removeCallbacks(refresh);main.removeCallbacks(clearNotice);hideNotice();
        if(mirror!=null){mirror.cancel();mirror=null;}
        body.removeAllViews();
        if(map!=null&&map.getParent() instanceof LinearLayout)((LinearLayout)map.getParent()).removeView(map);
        if(page==0&&!liveMap)showChart();
        else if(page==1||liveMap)showMirror();
        else if(page==2)showClass();
        else showKeys();
        if(worker!=null&&needsData())main.post(refresh);
    }
    private void showChart(){
        LinearLayout l=column();body.addView(l,new LayoutParams(-1,-1));
        if(map==null)map=new CompanionMapView(getContext(),skin.dark);
        l.addView(map,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout row=footer(l);
        action(row,"Locate · /loc","Send /loc in game chat",1,()->{
            if(!game.ready()||!locate.request()){flash("Return to your character in the game first.");return;}
            flash("Sent /loc. Enable /log on in EQ to read the result here.");
            main.removeCallbacks(refresh);main.postDelayed(refresh,3700);
        });
        action(row,"Game map","Show the live game and map controls",1,()->{liveMap=true;showPage();});
    }
    private void showMirror(){
        LinearLayout l=column();body.addView(l,new LayoutParams(-1,-1));
        mirror=new CompanionMirror(getContext(),game,liveMap?"map":"inventory");
        l.addView(mirror,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout row=footer(l);
        if(liveMap){
            action(row,"Chart","Return to the zone chart",1.3f,()->{liveMap=false;showPage();});
            action(row,"Map · M","Send the M key to the game",1.5f,()->send("KeyM"));
        }else{
            action(row,"Bags · I","Toggle the EQ inventory with I",1.47f,()->send("KeyI"));
            TextView use=action(row,"Use","Right-click the next item",1,()->{
                if(!mirror.hasFrame()||!game.canPoint()){flash("Return to the game and turn off mouse look.");return;}
                mirror.toggleRightClick();
            });
            mirror.setRightClickListener(()->{
                boolean armed=mirror!=null&&mirror.rightClickArmed();
                use.setSelected(armed);use.setText(armed?"Use ✓":"Use");
            });
            action(row,"Stone","Frame the default 1280 × 720 StoneUI inventory",1.12f,()->{
                if(!mirror.focusInventory())flash("For the StoneUI crop use 1280 × 720, or pinch and pan with two fingers.");
            });
        }
        action(row,"−","Zoom out",.78f,()->mirror.zoomOut());
        action(row,"Fit","Show the entire game",.81f,()->mirror.resetZoom());
        action(row,"+","Zoom in",.78f,()->mirror.zoomIn());
        TextView help=skin.label(liveMap?"M toggles the game map  ·  Pinch to zoom":
                "Tap or drag items  ·  Hold to use  ·  Pinch to zoom",12,false);
        help.setSingleLine();help.setAutoSizeTextTypeUniformWithConfiguration(8,13,1,TypedValue.COMPLEX_UNIT_DIP);
        l.addView(help,new LinearLayout.LayoutParams(-1,skin.dp(21)));
    }
    private void showClass(){
        LinearLayout l=column();body.addView(l,new LayoutParams(-1,-1));
        hero=skin.label("Waiting for character",25,true);
        hero.setSingleLine();hero.setAutoSizeTextTypeUniformWithConfiguration(11,26,1,TypedValue.COMPLEX_UNIT_DIP);
        hero.setPadding(skin.dp(10),0,skin.dp(10),0);
        l.addView(hero,new LinearLayout.LayoutParams(-1,skin.dp(42)));
        emblem=new CompanionEmblem(getContext(),skin.dark);
        if(work!=null)emblem.setProfileWork(work);
        l.addView(emblem,new LinearLayout.LayoutParams(-1,0,1));
        subtitle=skin.label("Enter the world to see your primary class.",17,true);
        subtitle.setTextColor(skin.accent);subtitle.setSingleLine();
        subtitle.setPadding(skin.dp(8),0,skin.dp(8),0);
        subtitle.setAutoSizeTextTypeUniformWithConfiguration(10,20,1,TypedValue.COMPLEX_UNIT_DIP);
        l.addView(subtitle,new LinearLayout.LayoutParams(-1,skin.dp(43)));
        updateClass(null);
    }
    private void updateClass(JSONObject data){
        int id=data!=null?data.optInt("class_id",0):0;
        if(id<1||id>16)id=0;
        String name=data==null?"":data.optString("character","");
        String title=CompanionEmblem.className(id);
        int level=data==null?0:data.optInt("level");
        hero.setText(name.isEmpty()?"Waiting for character":name);
        subtitle.setText(id==0?"Enter the world to see your primary class.":
                (level>0?"Level "+level+"   ·   ":"")+title);
        emblem.setClassId(id);
        emblem.setContentDescription(id==0?"No class selected":title+" class icon");
    }

    private void showKeys(){
        LinearLayout grid=column();
        int columns=getResources().getDisplayMetrics().widthPixels>getResources().getDisplayMetrics().heightPixels*1.55f?6:4;
        int gap=skin.dp(4);grid.setPadding(gap,gap,gap,gap);
        LinearLayout row=null;
        for(int i=0;i<12;i++){
            if(i%columns==0){
                row=bar();LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,0,1);
                if(i!=0)p.topMargin=gap;
                grid.addView(row,p);
            }
            String binding=options.binding(i),key=CompanionOptions.keyName(binding),label=options.caption(i);
            boolean enabled=!"Off".equals(binding);
            LinearLayout button=column();
            button.setGravity(Gravity.CENTER);button.setBackground(skin.keyFrame());
            button.setPadding(gap,gap,gap,gap);
            TextView symbol=skin.label(key,28,true);
            symbol.setTextColor(skin.accent);symbol.setSingleLine();
            symbol.setAutoSizeTextTypeUniformWithConfiguration(10,36,1,TypedValue.COMPLEX_UNIT_DIP);
            button.addView(symbol,new LinearLayout.LayoutParams(-1,0,label.isEmpty()?1:1.65f));
            if(!label.isEmpty()){
                TextView name=skin.label(label,14,false);
                name.setTextColor(skin.ink);name.setMaxLines(2);name.setEllipsize(TextUtils.TruncateAt.END);
                name.setAutoSizeTextTypeUniformWithConfiguration(9,16,1,TypedValue.COMPLEX_UNIT_DIP);
                button.addView(name,new LinearLayout.LayoutParams(-1,0,1));
            }
            button.setContentDescription("Slot "+(i+1)+", "+key+(label.isEmpty()?"":", "+label));
            if(enabled)button.setOnClickListener(v->send(binding));else button.setAlpha(.45f);
            cell(row,button,1);
        }
        body.addView(grid,new LayoutParams(-1,-1));
    }

    private boolean needsData(){return page==2||page==0&&!liveMap;}
    private void read(){
        if(worker==null||!needsData())return;
        final int ticket=generation;
        final boolean chart=page==0;
        final String key=chart?map.mapKey():"";
        worker.execute(()->{
            JSONObject data=null;
            try{
                JSONObject sample=source.read(chart,key);
                if(sample!=null&&game.profile.equals(sample.optString("profile")))data=sample;
            }catch(Exception ignored){ /* A stopped service or a zoning character has no reliable position. */ }
            final JSONObject result=data;
            main.post(()->{
                if(worker==null||generation!=ticket)return;
                if(chart)map.update(result);else updateClass(result);
                main.removeCallbacks(refresh);
                main.postDelayed(refresh,chart?4000:10000);
            });
        });
    }
    @Override protected void onAttachedToWindow(){
        super.onAttachedToWindow();
        worker=Executors.newSingleThreadExecutor(r->new Thread(r,"TRASC companion status"));
        if(needsData())main.post(refresh);
    }
    @Override protected void onDetachedFromWindow(){
        generation++;main.removeCallbacksAndMessages(null);
        if(worker!=null){worker.shutdownNow();worker=null;}
        if(mirror!=null)mirror.cancel();
        game.cancel();
        super.onDetachedFromWindow();
    }
}
