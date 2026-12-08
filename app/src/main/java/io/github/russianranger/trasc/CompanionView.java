package io.github.russianranger.trasc;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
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
        JSONObject read(String panel,String knownMap) throws Exception;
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
    private int page=-1;
    private volatile int generation;
    private boolean liveMap;
    private CompanionMapView map;
    private CompanionClassView classes;
    private CompanionActionsView actions;
    private CompanionInventoryView inventory;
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
        classes=null;actions=null;inventory=null;
        if(map!=null&&map.getParent() instanceof LinearLayout)((LinearLayout)map.getParent()).removeView(map);
        if(page==0&&!liveMap)showChart();
        else if(liveMap)showMirror();
        else if(page==1){
            inventory=new CompanionInventoryView(getContext(),game,options,skin,work,this::refreshPanel);
            inventory.setMover(this::move);
            body.addView(inventory,new LayoutParams(-1,-1));
        }else if(page==2){
            classes=new CompanionClassView(getContext(),game,options,work,skin);
            body.addView(classes,new LayoutParams(-1,-1));
        }else{
            actions=new CompanionActionsView(getContext(),game,options,skin,work);
            actions.setPageChanged(this::refreshPanel);
            body.addView(actions,new LayoutParams(-1,-1));
        }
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
        mirror=new CompanionMirror(getContext(),game,"map");
        l.addView(mirror,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout row=footer(l);
        action(row,"Chart","Return to the zone chart",1.3f,()->{liveMap=false;showPage();});
        action(row,"Map · M","Send the M key to the game",1.5f,()->send("KeyM"));
        action(row,"−","Zoom out",.78f,()->mirror.zoomOut());
        action(row,"Fit","Show the entire game",.81f,()->mirror.resetZoom());
        action(row,"+","Zoom in",.78f,()->mirror.zoomIn());
    }

    private void move(JSONObject request,java.util.function.Consumer<String> complete){
        if(worker==null||inventory==null||!inventory.browsing()||!game.ready()){
            complete.accept("Return to your character in EQ first.");
            return;
        }
        // Suppress a late pre-move snapshot. Finish() schedules the next fresh read.
        final int ticket=++generation;
        main.removeCallbacks(refresh);
        worker.execute(()->{
            if(ticket!=generation)return;
            String message;
            try { message=game.move(request); }
            catch(Exception unavailable){ message="Move unconfirmed. Check both slots in EQ."; }
            final String result=message;
            main.post(()->{
                if(worker!=null&&generation==ticket)complete.accept(result);
            });
        });
    }
    private boolean needsData(){
        return classes!=null || page==0&&!liveMap || inventory!=null&&inventory.browsing()
                || actions!=null&&actions.activeSpells();
    }
    private void refreshPanel(){
        generation++;
        main.removeCallbacks(refresh);
        if(worker!=null&&needsData())main.post(refresh);
    }
    private void read(){
        if(worker==null||!needsData())return;
        final int ticket=generation;
        final String panel=page==0?"map":page==1?"inventory":page==2?"class":"spells";
        final String key=page==0?map.mapKey():"";
        worker.execute(()->{
            if(generation!=ticket)return;
            JSONObject data=null;
            try{
                JSONObject sample=source.read(panel,key);
                if(sample!=null&&game.profile.equals(sample.optString("profile")))data=sample;
            }catch(Exception ignored){ /* The current character is unknown until the next local server response. */ }
            final JSONObject result=data;
            main.post(()->{
                if(worker==null||generation!=ticket||!needsData())return;
                if(page==0)map.update(result);
                else if(inventory!=null)inventory.update(result);
                else if(classes!=null)classes.update(result);
                else if(actions!=null)actions.update(result);
                main.removeCallbacks(refresh);
                main.postDelayed(refresh,page==0?4000:page==2?8000:2300);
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
