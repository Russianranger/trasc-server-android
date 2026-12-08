package io.github.russianranger.trasc;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.os.SystemClock;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;

/** Reflow individual visible EQ buttons, including native text, icons and cooldown overlays.
 * The saved spell list only annotates these live cells. All activations go through EQ. */
final class CompanionActionsView extends LinearLayout {
    private static final int SPELLS=2, KEYS=3;
    private static final String[] TITLES={"Bar 1","Bar 2","Spells","Keys"};
    private final CompanionGame game;
    private final CompanionOptions options;
    private final CompanionChrome skin;
    private final CompanionIcons icons;
    private final TextView[] tabs=new TextView[TITLES.length];
    private final TextView align, status, arm;
    private final FrameLayout content;
    private final LinearLayout footer;
    private final Slot[] slots=new Slot[12];
    private final Runnable tick=this::capture;
    private final Runnable expire=this::expireFrame;
    private Runnable pageChanged;
    private int page=-1, generation;
    private boolean visible, editing, armed;
    private long frameTime, messageUntil;
    private Bitmap frame, spare;
    private CompanionActionLayout layout;
    private JSONObject data;

    CompanionActionsView(Context c,CompanionGame game,CompanionOptions options,CompanionChrome skin,File work){
        super(c);
        this.game=game;this.options=options;this.skin=skin;icons=work==null?null:new CompanionIcons(work);
        setOrientation(VERTICAL);
        LinearLayout modes=row();
        addView(modes,new LayoutParams(-1,skin.dp(41)));
        for(int i=0;i<TITLES.length;i++){
            int index=i;
            tabs[i]=button(modes,TITLES[i],i==KEYS?"Custom keys":TITLES[i],i==SPELLS?1.18f:1,
                    ()->choose(index));
        }
        align=button(modes,"Align","Align visible slots",1,this::align);
        content=new FrameLayout(c);addView(content,new LayoutParams(-1,0,1));
        footer=row();addView(footer,new LayoutParams(-1,skin.dp(40)));
        status=skin.label("",12,false);
        status.setMaxLines(2);status.setEllipsize(TextUtils.TruncateAt.END);
        status.setAutoSizeTextTypeUniformWithConfiguration(9,14,1,TypedValue.COMPLEX_UNIT_DIP);
        addCell(footer,status,2.4f);
        arm=button(footer,"Enable taps","Enable taps",1,()->{
            if(!fresh()||editing||layout==null)return;
            armed=!armed;
            if(!armed)game.cancelPointer();
            options.store.edit().putString(preference(),armed?layout.encode():"preview:"+layout.encode()).apply();
            messageUntil=0;state();
        });
        String last=options.read("actionPage",TITLES[0]);
        int mode=0;
        for(int i=0;i<TITLES.length;i++)if(last.equals(TITLES[i]))mode=i;
        choose(mode);
    }
    void setPageChanged(Runnable callback){pageChanged=callback;}
    boolean activeSpells(){return page==SPELLS && !editing;}
    void update(JSONObject sample){
        data=sample!=null&&game.profile.equals(sample.optString("profile"))?sample:null;
        annotate();
    }

    private LinearLayout row(){
        LinearLayout r=new LinearLayout(getContext());r.setGravity(Gravity.CENTER);
        return r;
    }
    private void addCell(LinearLayout row,View child,float weight){
        LayoutParams p=new LayoutParams(0,-1,weight);
        if(row.getChildCount()>0)p.leftMargin=skin.dp(3);
        row.addView(child,p);
    }
    private TextView button(LinearLayout row,String name,String desc,float weight,Runnable fn){
        TextView b=skin.key(name,desc,false);b.setOnClickListener(v->fn.run());addCell(row,b,weight);return b;
    }
    private CompanionActionLayout preset(int width,int height){
        CompanionActionLayout p=new CompanionActionLayout(width,height,page);
        if(page==SPELLS&&"takp".equals(game.profile))p.eightGems();
        return p;
    }
    private String preference(){
        return options.prefix+"slots."+layout.width+"x"+layout.height+"."+page;
    }
    private void choose(int index){
        if(index==page&&!editing)return;
        boolean changed=page!=-1;
        stopFrames();
        if(changed)options.store.edit().putString(options.prefix+"actionPage",TITLES[index]).apply();
        editing=false;armed=false;layout=null;data=null;page=index;messageUntil=0;
        for(int i=0;i<tabs.length;i++){
            tabs[i].setSelected(i==page);
            tabs[i].setTextColor(i==page?0xffffde9f:skin.ink);
        }
        align.setVisibility(page==KEYS?GONE:VISIBLE);
        clearGrid();
        if(page==KEYS)grid(12);
        state();
        if(visible&&page!=KEYS)post(tick);
        if(changed&&pageChanged!=null)pageChanged.run();
    }

    private void clearGrid(){
        for(int i=0;i<slots.length;i++){
            if(slots[i]!=null&&icons!=null)icons.clear(slots[i].symbol);
            slots[i]=null;
        }
        content.removeAllViews();
    }

    private void grid(int count){
        clearGrid();
        LinearLayout cells=new LinearLayout(getContext());cells.setOrientation(VERTICAL);
        int columns=getResources().getDisplayMetrics().widthPixels>
                getResources().getDisplayMetrics().heightPixels*1.55f?6:4;
        if(count<=9)columns=Math.min(columns,count<=4?2:3);
        if(count==1)columns=1;
        int rows=(count+columns-1)/columns;
        int gap=skin.dp(3);
        cells.setPadding(0,gap,0,gap);
        for(int i=0;i<rows;i++){
            LinearLayout row=row();
            LayoutParams p=new LayoutParams(-1,0,1);
            if(i!=0)p.topMargin=gap;
            cells.addView(row,p);
            for(int j=0;j<columns;j++){
                int index=i*columns+j;
                View tile;
                if(index>=count)tile=new View(getContext());
                else if(page==KEYS)tile=customKey(index);
                else tile=slots[index]=new Slot(getContext(),index);
                addCell(row,tile,1);
            }
        }
        content.addView(cells,new FrameLayout.LayoutParams(-1,-1));
        annotate();
    }

    private View customKey(int index){
        String action=options.binding(index),key=CompanionOptions.keyName(action),label=options.caption(index);
        LinearLayout b=new LinearLayout(getContext());
        b.setOrientation(VERTICAL);b.setGravity(Gravity.CENTER);b.setBackground(skin.keyFrame());
        int gap=skin.dp(4);b.setPadding(gap,gap,gap,gap);
        TextView name=skin.label(key,28,true);name.setSingleLine();name.setTextColor(skin.accent);
        name.setAutoSizeTextTypeUniformWithConfiguration(10,36,1,TypedValue.COMPLEX_UNIT_DIP);
        b.addView(name,new LayoutParams(-1,0,1.65f));
        if(!label.isEmpty()){
            TextView caption=skin.label(label,14,false);caption.setTextColor(skin.ink);caption.setMaxLines(2);
            caption.setAutoSizeTextTypeUniformWithConfiguration(9,16,1,TypedValue.COMPLEX_UNIT_DIP);
            caption.setEllipsize(TextUtils.TruncateAt.END);
            b.addView(caption,new LayoutParams(-1,0,1));
        }
        b.setContentDescription("Slot "+(index+1)+", "+key+(label.isEmpty()?"":", "+label));
        if("Off".equals(action))b.setAlpha(.45f);
        else b.setOnClickListener(v->{
            if(!game.tap(action))message("Close launcher controls to send a key.");
        });
        return b;
    }
    private void annotate(){
        if(!activeSpells())return;
        JSONArray list=data==null?null:data.optJSONArray("spells");
        JSONObject[] gems=new JSONObject[12];
        for(int i=0;list!=null&&i<list.length()&&i<64;i++){
            JSONObject spell=list.optJSONObject(i);
            int slot=spell==null?-1:spell.optInt("slot",-1);
            if(slot>=0&&slot<gems.length)gems[slot]=spell;
        }
        for(int i=0;i<slots.length;i++)if(slots[i]!=null)slots[i].describe(gems[i]);
        state();
    }

    private final class Slot extends LinearLayout {
        final int index;
        final View art;
        final ImageView symbol;
        final LinearLayout detail;
        final TextView label;
        final Rect crop=new Rect();
        final RectF dest=new RectF();
        final Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
        int glyph=-1;
        Slot(Context context,int index){
            super(context);this.index=index;
            setOrientation(VERTICAL);setGravity(Gravity.CENTER);setBackground(skin.keyFrame());
            int pad=skin.dp(4);setPadding(pad,pad,pad,pad);
            int col=index%layout.columns,r=index/layout.columns;
            crop.set(layout.x(col),layout.y(r),layout.x(col+1),layout.y(r+1));
            art=new View(context){
                @Override protected void onDraw(Canvas canvas){
                    if(frame==null||!fresh())return;
                    float scale=Math.min(getWidth()/(float)crop.width(),getHeight()/(float)crop.height());
                    float w=crop.width()*scale,h=crop.height()*scale;
                    dest.set((getWidth()-w)/2f,(getHeight()-h)/2f,(getWidth()+w)/2f,(getHeight()+h)/2f);
                    canvas.drawBitmap(frame,crop,dest,paint);
                }
            };
            addView(art,new LayoutParams(-1,0,1));
            detail=row();
            symbol=new ImageView(context);
            symbol.setScaleType(ImageView.ScaleType.FIT_CENTER);symbol.setVisibility(GONE);
            detail.addView(symbol,new LayoutParams(skin.dp(18),skin.dp(18)));
            label=skin.label("",12,false);label.setSingleLine();label.setEllipsize(TextUtils.TruncateAt.END);
            label.setAutoSizeTextTypeUniformWithConfiguration(8,13,1,TypedValue.COMPLEX_UNIT_DIP);
            addCell(detail,label,1);
            detail.setVisibility(GONE);
            addView(detail,new LayoutParams(-1,skin.dp(19)));
            setOnClickListener(v->activate(index));describe(null);
        }
        void describe(JSONObject spell){
            String text=spell==null?"":spell.optString("name","").trim();
            int next=spell==null?-1:spell.optInt("icon",-1);
            if(!text.contentEquals(label.getText()))label.setText(text);
            if(glyph!=next){
                glyph=next;
                if(next>=0&&icons!=null)icons.spell(symbol,next);
                else {if(icons!=null)icons.clear(symbol);symbol.setVisibility(GONE);}
            }
            detail.setVisibility(text.isEmpty()?GONE:VISIBLE);
            setContentDescription(TITLES[page]+" slot "+(index+1)+(text.isEmpty()?"":", "+text));
        }
    }

    private void activate(int index){
        if(!armed){message("Check the visible slots, then enable taps.");return;}
        if(editing||layout==null||index>=layout.count||!fresh()){
            message("Waiting for a fresh game frame.");return;
        }
        if(!game.click(layout.centerX(index),layout.centerY(index),false)){
            message("Release other mouse controls first.");
        }
    }

    private void align(){
        if(!fresh()||layout==null||editing)return;
        editing=true;
        generation++;removeCallbacks(tick);removeCallbacks(expire);game.cancelPointer();
        clearGrid();
        CompanionActionLayout draft=new CompanionActionLayout(frame.getWidth(),frame.getHeight(),page);
        draft.restore(layout.encode());
        LinearLayout box=new LinearLayout(getContext());box.setOrientation(VERTICAL);
        TextView hint=skin.label("Drag corners around all slots. Drag inside to move.",12,false);
        hint.setSingleLine();hint.setAutoSizeTextTypeUniformWithConfiguration(8,14,1,TypedValue.COMPLEX_UNIT_DIP);
        box.addView(hint,new LayoutParams(-1,skin.dp(24)));
        CompanionBarEditor editor=new CompanionBarEditor(getContext(),frame,draft);
        box.addView(editor,new LayoutParams(-1,0,1));
        LinearLayout controls=row();
        box.addView(controls,new LayoutParams(-1,skin.dp(43)));
        TextView count=button(controls,"","Change slot count",1.3f,()->{});
        TextView grid=button(controls,"","Change grid shape",1,()->{});
        Runnable show=()->{
            count.setText(draft.count+" slots");
            grid.setText(draft.columns+" × "+draft.rows());
            editor.invalidate();
        };
        count.setOnClickListener(v->{draft.nextCount();show.run();});
        grid.setOnClickListener(v->{draft.nextShape();show.run();});
        button(controls,"Reset","Reset alignment",1,()->{
            draft.restore(preset(draft.width,draft.height).encode());show.run();
        });
        button(controls,"Cancel","Cancel alignment",1.1f,()->choose(page));
        button(controls,"Save","Save alignment",1,()->{
            // Always show the resulting slot crops before enabling input at new coordinates.
            if(draft.valid())options.store.edit().putString(preference(),"preview:"+draft.encode()).apply();
            choose(page);
        });
        show.run();
        content.addView(box,new FrameLayout.LayoutParams(-1,-1));
        state();
        if(pageChanged!=null)pageChanged.run();
    }

    private void message(String msg){
        status.setText(msg);messageUntil=SystemClock.uptimeMillis()+2000;
        removeCallbacks(resetMessage);postDelayed(resetMessage,2050);
    }
    private final Runnable resetMessage=this::state;
    private void state(){
        boolean live=page!=KEYS;
        footer.setVisibility(editing?GONE:VISIBLE);
        boolean usable=live&&!editing&&fresh();
        align.setEnabled(usable);align.setAlpha(usable?1f:.6f);
        arm.setVisibility(live?VISIBLE:GONE);
        arm.setEnabled(usable);arm.setSelected(armed);arm.setAlpha(usable?1f:.6f);
        String title=armed?"Taps on":"Enable taps";
        if(!title.contentEquals(arm.getText())){arm.setText(title);arm.setContentDescription(armed?"Disable taps":"Enable taps");}
        if(editing||SystemClock.uptimeMillis()<messageUntil)return;
        String info;
        if(!live)info="Edit in gear → Second screen → Customize hotkeys.";
        else if(!usable)info=game.ready()?"Waiting for a game frame…":"Return to the game to use this view.";
        else if(!game.canPoint())info="Release other mouse controls first.";
        else if(!armed)info="Check the slots. Use Align if needed.";
        else if(page==SPELLS&&data!=null&&data.has("spells"))info="Live gems · Saved spell names";
        else info="Live slots · Keep the bar visible in EQ.";
        if(!info.contentEquals(status.getText()))status.setText(info);
    }

    private boolean fresh(){
        return visible && frame!=null && game.ready() && frame.getWidth()==game.width() &&
                frame.getHeight()==game.height() && SystemClock.uptimeMillis()-frameTime<750;
    }
    private void invalidateCells(){
        for(Slot cell:slots)if(cell!=null)cell.art.invalidate();
    }
    private void expireFrame(){
        if(!fresh()){invalidateCells();state();}
    }
    private void missing(){
        if(frame!=null){
            spare=frame;frame=null;game.cancelPointer();invalidateCells();
        }
        state();postDelayed(tick,320);
    }
    private void capture(){
        if(!visible||editing||page==KEYS)return;
        int w=game.width(),h=game.height();
        if(!game.ready()||getWidth()==0||getHeight()==0||w<320||h<200||
                w>4096||h>2160||(long)w*h>4194304){missing();return;}
        if(layout==null||layout.width!=w||layout.height!=h){
            frame=spare=null;
            layout=preset(w,h);
            String stored=options.read("slots."+w+"x"+h+"."+page,"");
            armed=layout.restore(stored);
            if(!armed&&stored.startsWith("preview:"))layout.restore(stored.substring(8));
            grid(layout.count);
        }
        if(spare==null)spare=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
        Bitmap next=spare;
        int ticket=generation;
        game.capture(next,ok->{
            if(ticket!=generation||!visible||editing)return;
            if(!ok||!game.ready()||game.width()!=w||game.height()!=h){missing();return;}
            spare=frame;frame=next;frameTime=SystemClock.uptimeMillis();
            invalidateCells();state();
            removeCallbacks(expire);postDelayed(expire,760);
            postDelayed(tick,250);
        });
    }
    private void stopFrames(){
        generation++;removeCallbacks(tick);removeCallbacks(expire);removeCallbacks(resetMessage);
        frame=spare=null;game.cancelPointer();
    }
    private void shown(boolean next){
        if(visible==next)return;
        visible=next;
        if(!next){stopFrames();if(icons!=null)icons.close();return;}
        if(editing)choose(page);
        else if(page!=KEYS)post(tick);
    }
    @Override protected void onAttachedToWindow(){
        super.onAttachedToWindow();shown(isShown()&&getWindowVisibility()==VISIBLE);
    }
    @Override public void onVisibilityAggregated(boolean value){
        super.onVisibilityAggregated(value);shown(value&&isAttachedToWindow());
    }
    @Override protected void onDetachedFromWindow(){shown(false);super.onDetachedFromWindow();}
}
