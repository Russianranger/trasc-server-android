package io.github.russianranger.trasc;

import android.content.Context;
import android.text.TextUtils;
import android.util.TypedValue;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;
import java.io.File;

/** Saved inventory can be browsed without opening or moving any window in the game.
 *  Moves go through the local zone. The live surface retains ordinary EQ controls. */
final class CompanionInventoryView extends LinearLayout {
    private final CompanionChrome skin;
    private final CompanionGame game;
    private final CompanionOptions options;
    private final File work;
    private final Runnable change;
    private final CompanionBagsView bags;
    private final TextView browse,live,find,auto,use,help,stone;
    private final LinearLayout controls;
    private final CompanionMirror mirror;
    private JSONObject selection;
    private boolean following, active;
    private int attempts;
    private final Runnable tryFind=this::findWhenReady;
    private final Runnable defaultHelp=this::showHelp;

    CompanionInventoryView(Context c,CompanionGame game,CompanionOptions options,CompanionChrome skin,File work,Runnable change){
        super(c);
        this.skin=skin;this.game=game;this.options=options;this.work=work;this.change=change;
        setOrientation(VERTICAL);
        LinearLayout top=new LinearLayout(c);
        addView(top,new LayoutParams(-1,skin.dp(40)));
        browse=key(top,"Bags","Browse saved bags",1,()->page(false,null));
        live=key(top,"Live EQ","Live inventory controls",1.15f,()->page(true,null));
        key(top,"Bags · I","Toggle the EQ inventory with I",1.26f,this::toggleInventory);
        find=key(top,"Locate","Locate selected artwork",1.1f,this::locate);
        bags=new CompanionBagsView(c,game,options,skin,work,item->page(true,item),change);
        addView(bags,new LayoutParams(-1,0,1));
        mirror=new CompanionMirror(c,game,"inventory");
        mirror.inventoryMode(this::message);
        addView(mirror,new LayoutParams(-1,0,1));
        stone=key(top,"Stone","Frame the standard StoneUI inventory",1,()->{
            if(!mirror.focusInventory())message("Stone fits the 1280 × 720 layout. Use Focus for other sizes.");
        });
        controls=new LinearLayout(c);addView(controls,new LayoutParams(-1,skin.dp(41)));
        key(controls,"Focus","Point to a bag without clicking it",1,()->{
            if(!mirror.hasFrame()){message("Return to the game to focus a bag.");return;}
            mirror.chooseArea();
        });
        use=key(controls,"Use","Right-click the next item",.9f,()->{
            if(!mirror.hasFrame()||!game.canPoint()){message("Close the gear menu and release other mouse controls.");return;}
            mirror.toggleRightClick();
        });
        mirror.setRightClickListener(()->{
            boolean armed=mirror.rightClickArmed();
            use.setSelected(armed);use.setText(armed?"Use ✓":"Use");
            if(armed)message("Tap the item once to right-click.");else showHelp();
        });
        key(controls,"Back","Restore the previous crop",.92f,()->{
            if(mirror.restoreCrop())showHelp();else message("No previous crop. Use Focus to frame a window.");
        });
        key(controls,"Fit","Show the entire game",.72f,()->{mirror.resetZoom();showHelp();});
        auto=key(controls,"Follow","Automatically frame new windows",1.1f,()->{
            setFollow(!following);
            options.store.edit().putBoolean(options.prefix+"follow",following).apply();
            message(following?"Follow on. New dialogs can move the view.":"Follow off. Tap Focus to choose a window.");
        });
        setFollow(!Boolean.FALSE.equals(options.store.getAll().get(options.prefix+"follow")));
        help=skin.label("",12,false);
        help.setAutoSizeTextTypeUniformWithConfiguration(9,14,1,TypedValue.COMPLEX_UNIT_DIP);
        help.setSingleLine();help.setEllipsize(TextUtils.TruncateAt.END);
        addView(help,new LayoutParams(-1,skin.dp(23)));
        page(false,null);
    }
    private TextView key(LinearLayout row,String title,String description,float weight,Runnable action){
        TextView v=skin.key(title,description,false);
        v.setOnClickListener(clicked->action.run());
        LayoutParams p=new LayoutParams(0,-1,weight);
        if(row.getChildCount()>0)p.leftMargin=skin.dp(3);
        row.addView(v,p);return v;
    }
    private void setFollow(boolean value){
        following=value;
        mirror.follow(value);
        auto.setSelected(value);auto.setText(value?"Follow ✓":"Follow");
    }
    private void message(String text){
        help.setText(text);removeCallbacks(defaultHelp);postDelayed(defaultHelp,3900);
    }
    private void showHelp(){
        removeCallbacks(defaultHelp);
        if(selection!=null){
            String container=selection.optString("container_name","");
            help.setText(selection.optString("name","Item")+(container.isEmpty()?"":"  ·  "+container)+"  ·  Check before tapping");
        }else help.setText("Tap or drag  ·  Hold to use  ·  Pinch to zoom  ·  Focus to reframe");
    }
    boolean browsing(){return !active;}
    void update(JSONObject data){if(!active)bags.update(data);}
    private void page(boolean liveMode,JSONObject item){
        boolean changed=liveMode!=active;
        active=liveMode;
        if(!active||item!=null)selection=item;
        removeCallbacks(tryFind);removeCallbacks(defaultHelp);
        browse.setSelected(!active);live.setSelected(active);
        bags.setVisibility(active?GONE:VISIBLE);
        mirror.setVisibility(active?VISIBLE:GONE);
        find.setVisibility(active&&selection!=null?VISIBLE:GONE);
        stone.setVisibility(active&&selection==null?VISIBLE:GONE);
        help.setVisibility(active?VISIBLE:GONE);controls.setVisibility(active?VISIBLE:GONE);
        if(active){
            showHelp();
            if(item!=null)locate();
        }
        if(changed)change.run();
    }
    private void toggleInventory(){
        if(!game.ready()){message("Close the gear menu and return to EQ.");return;}
        // Let the first frame arrive if opening from saved Bags. Do not delay
        // or replay a keypress after tab switches or activity pauses.
        if(!active)page(true,null);
        mirror.watchWindow();
        if(!game.tap("KeyI"))message("Close the gear menu and return to EQ.");
        else message("Inventory toggled. Tap Focus, then a window to enlarge it.");
    }
    void setMover(CompanionBagsView.Mover mover){ bags.setMover(mover); }

    private void locate(){
        removeCallbacks(tryFind);attempts=0;
        postDelayed(tryFind,90);
    }
    private void findWhenReady(){
        if(!isAttachedToWindow()||!active||selection==null)return;
        if(!mirror.hasFrame()&&++attempts<10){postDelayed(tryFind,100);return;}
        mirror.locate(work,selection.optInt("icon",0));
    }
    @Override protected void onDetachedFromWindow(){
        removeCallbacks(tryFind);removeCallbacks(defaultHelp);super.onDetachedFromWindow();
    }
}
