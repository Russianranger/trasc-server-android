package io.github.russianranger.trasc;

import android.app.*;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import org.json.JSONObject;
import java.io.*;
import java.util.concurrent.*;

/** The embedded Wine display. Android Back returns to management without killing the server. */
public final class ClientActivity extends Activity {
    private ClientRuntime runtime;
    private CompanionDisplay secondScreen;
    private CompanionOptions secondOptions;
    private CompanionArtPicker secondArt;
    private Button secondButton;
    private boolean secondDark;
    private int secondStart;
    private ControllerManager controller;
    private ClientView display;
    private WorldProfiles.Lease profileLease;
    private File profileWork,profileRun;
    private NativePresentation nativeDisplay;
    private volatile boolean nativeActive;
    private String presentationFallback="";
    private TextView status,layerBanner;
    private final Runnable hideLayer=()->{if(layerBanner!=null)layerBanner.animate().alpha(0f).setDuration(250).start();};
    private FrameLayout menuLayer;
    private LinearLayout menu;
    private ImageButton gear;
    private Button lookButton,lookMenuButton;
    private FrameLayout controlsHost;
    private FrameLayout.LayoutParams gearPosition,lookPosition;
    private android.content.SharedPreferences controlsPreferences;
    private String controlsPreferencePrefix;
    private float controlsX=1f,controlsY;
    private int controlsInsetLeft,controlsInsetTop,controlsInsetRight,controlsInsetBottom;
    private boolean lookTileVisible=true,controlsDragging;
    private ClientOverlayPosition.Drag controlsDrag;
    private boolean takpWorld;
    private boolean menuOpen, keyboardOpen, mappingsOpen;
    private String displayError;
    private boolean failureShown;
    private int commandGeneration;
    private boolean commandPending;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final Runnable refresh=new Runnable(){@Override public void run(){
        try {
            JSONObject state=runtime.state(),launch=state.optJSONObject("launch");
            String phase=launch==null?runtime.status:launch.optString("phase").replace('_',' ');
            boolean alive=runtime.alive();if(!alive){phase="Client stopped · return to Client tab to launch again";display.input.setMouseLook(false);}
            updateLookControls();
            if(secondScreen!=null) {
                secondScreen.setRunning(alive && !failureShown);
                if(menuOpen)updateSecondLabel();
            }
            if(launch!=null&&launch.has("error"))phase=launch.optString("error");
            if(displayError!=null&&(launch==null||!launch.has("error")))phase=displayError;
            status.setText(phase+(launch!=null&&launch.optBoolean("native_loaded")?" · native dinput8 loaded":"")+
                (launch!=null&&launch.optBoolean("system_dinput8_loaded")?" · system DirectInput loaded":"")+"\nLayer "+controller.layerLabel()+display.measure(launch));
            if(launch!=null&&launch.has("error")&&!failureShown&&hasWindowFocus()&&!isFinishing()) {
                failureShown=true;controller.capture(false);display.input.releaseAll();setMenuOpen(true);
                new AlertDialog.Builder(ClientActivity.this).setTitle("Client startup failed").setMessage(launch.optString("error"))
                    .setPositiveButton("Return to Launcher",(dialog,which)->finish()).setCancelable(false).show();
            }
        }catch(Exception e){status.setText(e.getMessage());}
        handler.postDelayed(this,1000);
    }};
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);setVolumeControlStream(android.media.AudioManager.STREAM_MUSIC);runtime=ClientRuntime.get(this);
        try{profileLease=runtime.server.profiles.enter(runtime.server.profiles.current());profileWork=runtime.server.work;profileRun=runtime.run;takpWorld=runtime.server.profiles.activeFamily().equals("takp");}catch(IOException e){finish();return;}
        controlsPreferences=getSharedPreferences("client-controls",MODE_PRIVATE);controlsPreferencePrefix=runtime.server.profiles.current()+".";
        controlsX=ClientOverlayPosition.normalized(controlsPreferences.getFloat(controlsPreferencePrefix+"x",1f),1f);controlsY=ClientOverlayPosition.normalized(controlsPreferences.getFloat(controlsPreferencePrefix+"y",0f),0f);
        lookTileVisible=controlsPreferences.getBoolean(controlsPreferencePrefix+"look_tile",true);controlsDrag=new ClientOverlayPosition.Drag(ViewConfiguration.get(this).getScaledTouchSlop());
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        FrameLayout layout=new FrameLayout(this);controlsHost=layout;layout.setBackgroundColor(Color.BLACK);
        display=new ClientView();
        try{JSONObject state=runtime.state(),launch=state.optJSONObject("launch");nativeActive=launch!=null&&launch.optString("presentation_active").equals("native_surface");if(launch!=null)presentationFallback=launch.optString("presentation_fallback","");}catch(Exception ignored){}
        if(nativeActive){
            nativeDisplay=new NativePresentation(this,runtime.frameSocket(),new NativePresentation.Events(){
                public void failed(String reason){fallbackPresentation(reason);}
                public void size(int width,int height){display.frameWidth=width;display.frameHeight=height;display.input.size(width,height);display.arrangeSurface();}
            });layout.addView(nativeDisplay,new FrameLayout.LayoutParams(-1,-1,Gravity.CENTER));
        }
        layout.addView(display,new FrameLayout.LayoutParams(-1,-1));
        // A separate overlay never changes the framebuffer's size or touch map.
        menuLayer=new FrameLayout(this);menuLayer.setVisibility(View.GONE);
        menuLayer.setOnClickListener(v->setMenuOpen(false));
        layout.addView(menuLayer,new FrameLayout.LayoutParams(-1,-1));
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(false);
        menu=new LinearLayout(this);menu.setOrientation(LinearLayout.VERTICAL);menu.setPadding(dp(12),dp(8),dp(12),dp(12));
        menu.setBackground(panelBackground(0xd010191c));menu.setOnClickListener(v->{});
        addMenuButton("Return to Launcher",v->finish());
        addMenuButton("Keyboard",v->textDialog());
        addMenuButton("Controller mappings",v->controllerDialog());
        String world=runtime.server.profiles.current();
        secondOptions=new CompanionOptions(this,world);
        secondScreen=new CompanionDisplay(this,context->new CompanionView(context,companionGame(),
                secondOptions,profileWork,(panelName,known)->{
                    JSONObject args=new JSONObject().put("__profile",world).put("map","map".equals(panelName)).put("map_key",known).put("panel",panelName);
                    JSONObject reply=runtime.server.request("companion_status",args,4500);
                    return reply.optBoolean("ok")?reply.optJSONObject("result"):null;
                },()->{
                    if(!companionGame().ready())return false;
                    sendGameCommand(GameCommand.chat("/loc"),"Location requested");
                    return true;
                }));
        secondArt=new CompanionArtPicker(this,runtime.server.profiles,world,profileWork,secondScreen,saved);
        secondButton=addMenuButton("Second screen",v->secondOptions.show(this,secondScreen,secondArt,()->{
            applySecondScreen();
            setMenuOpen(false);
            Toast.makeText(this,"Second screen · "+secondScreen.status(),Toast.LENGTH_SHORT).show();
        }));
        if(takpWorld){
            lookMenuButton=addMenuButton("Enable mouse look",v->{setMenuOpen(false);changeMouseLook(true);});lookMenuButton.setEnabled(false);
            CheckBox showLook=new CheckBox(this);showLook.setText("Show mouse look tile");showLook.setTextColor(Color.WHITE);showLook.setMinHeight(dp(48));showLook.setChecked(lookTileVisible);
            showLook.setOnCheckedChangeListener((button,shown)->{lookTileVisible=shown;lookButton.setVisibility(shown?View.VISIBLE:View.GONE);controlsPreferences.edit().putBoolean(controlsPreferencePrefix+"look_tile",shown).apply();positionControls();});menu.addView(showLook,new LinearLayout.LayoutParams(-1,dp(48)));
        }
        addMenuButton("Move client controls",v->controlsPositionDialog());
        addMenuButton("Reset controls position",v->{controlsX=1f;controlsY=0f;positionControls();saveControlsPosition();});
        addMenuButton("Toggle classic NPC models (#tim)",v->classicNpcs());
        addMenuButton("Apply StoneUI viewport",v->viewport(false));
        addMenuButton("Restore full viewport",v->viewport(true));
        addMenuButton("Capture external mouse",v->{setMenuOpen(false);display.post(()->display.requestPointerCapture());});
        addMenuButton("Esc",v->{setMenuOpen(false);display.input.key("escape",0xff1b,true);display.input.key("escape",0xff1b,false);});
        status=new TextView(this);status.setTextColor(0xffe2eded);status.setTextSize(12);status.setPadding(dp(4),dp(10),dp(4),0);
        menu.addView(status);scroll.addView(menu);
        FrameLayout.LayoutParams panel=new FrameLayout.LayoutParams(dp(280),-2,Gravity.TOP|Gravity.RIGHT);
        panel.setMargins(dp(12),dp(68),dp(12),dp(12));menuLayer.addView(scroll,panel);
        gear=new ImageButton(this);gear.setImageResource(R.drawable.ic_client_gear);gear.setPadding(dp(12),dp(12),dp(12),dp(12));
        gear.setContentDescription("Open client controls. Drag to move.");gear.setTooltipText("Client controls · drag to move");
        gear.setBackground(new RippleDrawable(ColorStateList.valueOf(0x55ffffff),panelBackground(0x6010191c),null));
        gear.setOnClickListener(v->setMenuOpen(!menuOpen));
        gear.setOnTouchListener((view,event)->dragControls(event));
        gearPosition=new FrameLayout.LayoutParams(dp(48),dp(48),Gravity.TOP|Gravity.LEFT);
        layout.addView(gear,gearPosition);
        lookPosition=new FrameLayout.LayoutParams(dp(80),dp(48),Gravity.TOP|Gravity.LEFT);
        if(takpWorld){
            lookButton=new Button(this);lookButton.setText("Look off");lookButton.setAllCaps(false);lookButton.setTextSize(12);lookButton.setTextColor(Color.WHITE);lookButton.setPadding(dp(4),0,dp(4),0);lookButton.setMinWidth(0);lookButton.setMinHeight(dp(48));lookButton.setEnabled(false);
            lookButton.setBackground(new RippleDrawable(ColorStateList.valueOf(0x55ffffff),panelBackground(0x8010191c),null));lookButton.setContentDescription("Mouse look off. Tap to enable mouse look.");
            lookButton.setOnClickListener(v->{boolean enabled=!display.input.mouseLookEnabled();if(menuOpen)setMenuOpen(false);changeMouseLook(enabled);});
            lookButton.setVisibility(lookTileVisible?View.VISIBLE:View.GONE);layout.addView(lookButton,lookPosition);
        }
        layout.addOnLayoutChangeListener((view,l,t,r,b,oldL,oldT,oldR,oldB)->{if(r-l!=oldR-oldL||b-t!=oldB-oldT){cancelControlsGesture();positionControls();}});
        layerBanner=new TextView(this);layerBanner.setTextColor(0xb3ffffff);layerBanner.setTextSize(16);layerBanner.setGravity(Gravity.CENTER);layerBanner.setPadding(dp(12),dp(6),dp(12),dp(6));
        layerBanner.setBackground(panelBackground(0x28081010));layerBanner.setShadowLayer(dp(2),0,dp(1),0x66000000);layerBanner.setAlpha(0f);layerBanner.setMaxLines(1);layerBanner.setEllipsize(android.text.TextUtils.TruncateAt.END);
        layerBanner.setClickable(false);layerBanner.setFocusable(false);
        FrameLayout.LayoutParams layerPosition=new FrameLayout.LayoutParams(-2,-2,Gravity.TOP|(takpWorld?Gravity.LEFT:Gravity.CENTER_HORIZONTAL));layerPosition.topMargin=dp(12);if(takpWorld)layerPosition.leftMargin=dp(12);layout.addView(layerBanner,layerPosition);
        // Keep controls clear of display cutouts and temporarily revealed bars.
        layout.setOnApplyWindowInsetsListener((view,insets)->{
            int left=insets.getSystemWindowInsetLeft(),top=insets.getSystemWindowInsetTop(),right=insets.getSystemWindowInsetRight(),bottom=insets.getSystemWindowInsetBottom();
            if(Build.VERSION.SDK_INT>=28&&insets.getDisplayCutout()!=null){DisplayCutout cutout=insets.getDisplayCutout();left=Math.max(left,cutout.getSafeInsetLeft());top=Math.max(top,cutout.getSafeInsetTop());right=Math.max(right,cutout.getSafeInsetRight());bottom=Math.max(bottom,cutout.getSafeInsetBottom());}
            if(controlsInsetLeft!=left||controlsInsetTop!=top||controlsInsetRight!=right||controlsInsetBottom!=bottom)cancelControlsGesture();
            controlsInsetLeft=left;controlsInsetTop=top;controlsInsetRight=right;controlsInsetBottom=bottom;positionControls();
            panel.setMargins(dp(12)+left,dp(68)+top,dp(12)+right,dp(12)+bottom);scroll.setLayoutParams(panel);
            layerPosition.topMargin=dp(12)+top;if(takpWorld)layerPosition.leftMargin=dp(12)+left;
            layerBanner.setMaxWidth(Math.max(dp(1),getResources().getDisplayMetrics().widthPixels-dp(takpWorld?176:140)-left-right));layerBanner.setLayoutParams(layerPosition);
            return insets;
        });
        setContentView(layout);immersive();
        controller=new ControllerManager(this,profileWork,runtime.server.profiles.activeFamily(),event->{
            switch(event.optString("type")) {
                case "button":if(event.optString("action").equals("ClientMenu")){setMenuOpen(true);break;}if(event.optString("action").equals("MouseLookToggle")){if(event.optBoolean("down"))changeMouseLook(!display.input.mouseLookEnabled());break;}display.input.action(event.optString("action"),event.optBoolean("down"));break;
                case "pointer":display.input.move((float)event.optDouble("x"),(float)event.optDouble("y"));break;
                case "wheel":display.input.wheel(event.optInt("y"));break;
                case "layer":display.input.setMouseLook(false);showLayer(event.optInt("x")+1,event.optString("action"));break;
                case "capture":if(!event.optBoolean("down"))display.input.setMouseLook(false);break;
            }
        });
        setMenuOpen(false);display.connect();handler.post(refresh);
    }
    private void showLayer(int index,String name){handler.removeCallbacks(hideLayer);layerBanner.animate().cancel();layerBanner.setText("Layer "+index+" · "+name);layerBanner.setAlpha(1f);handler.postDelayed(hideLayer,1500);}
    private ClientOverlayPosition.Area controlsArea(){return new ClientOverlayPosition.Area(controlsHost.getWidth(),controlsHost.getHeight(),controlsInsetLeft,controlsInsetTop,controlsInsetRight,controlsInsetBottom,dp(12),dp(48),dp(48));}
    private void positionControls(){
        if(gear==null||controlsHost.getWidth()==0||controlsHost.getHeight()==0)return;
        ClientOverlayPosition.Placement position=controlsArea().place(controlsX,controlsY,dp(80),dp(12),lookButton!=null&&lookTileVisible);
        if(gearPosition.leftMargin!=position.gearLeft||gearPosition.topMargin!=position.gearTop){gearPosition.setMargins(position.gearLeft,position.gearTop,0,0);gear.setLayoutParams(gearPosition);}
        if(lookButton!=null&&(lookPosition.leftMargin!=position.lookLeft||lookPosition.topMargin!=position.lookTop)){lookPosition.setMargins(position.lookLeft,position.lookTop,0,0);lookButton.setLayoutParams(lookPosition);}
    }
    private void saveControlsPosition(){controlsPreferences.edit().putFloat(controlsPreferencePrefix+"x",controlsX).putFloat(controlsPreferencePrefix+"y",controlsY).apply();}
    private boolean dragControls(MotionEvent event){
        switch(event.getActionMasked()){
            case MotionEvent.ACTION_DOWN:
                controlsDrag.start(event.getRawX(),event.getRawY(),gearPosition.leftMargin,gearPosition.topMargin);gear.setPressed(true);return true;
            case MotionEvent.ACTION_MOVE:
                if(controlsDrag.move(event.getRawX(),event.getRawY())){
                    if(!controlsDragging){controlsDragging=true;gear.setPressed(false);setMenuOpen(false);cancelCommand();if(controller!=null)controller.capture(false);}
                    ClientOverlayPosition.Point point=controlsDrag.position(event.getRawX(),event.getRawY());ClientOverlayPosition.Point normalized=controlsArea().normalize(point.x,point.y);controlsX=normalized.x;controlsY=normalized.y;positionControls();
                }
                return true;
            case MotionEvent.ACTION_UP:
                boolean click=controlsDrag.finish();gear.setPressed(false);finishControlsDrag();if(click)gear.performClick();return true;
            case MotionEvent.ACTION_CANCEL:case MotionEvent.ACTION_POINTER_DOWN:case MotionEvent.ACTION_POINTER_UP:
                cancelControlsGesture();return true;
            default:return true;
        }
    }
    private void finishControlsDrag(){if(controlsDragging){controlsDragging=false;saveControlsPosition();if(controller!=null)controller.capture(gameInputActive());}}
    private void cancelControlsGesture(){if(controlsDrag!=null)controlsDrag.cancel();if(gear!=null)gear.setPressed(false);finishControlsDrag();}
    private void controlsPositionDialog(){
        new AlertDialog.Builder(this).setTitle("Move client controls").setItems(new String[]{"Upper left","Upper right","Lower left","Lower right","Center"},(dialog,which)->{
            controlsX=which==4?.5f:which%2==0?0f:1f;controlsY=which==4?.5f:which<2?0f:1f;positionControls();saveControlsPosition();
        }).setNegativeButton("Cancel",null).show();
    }
    private void updateLookControls(){if(lookButton==null)return;boolean ready=runtime.alive()&&display.relative!=null&&!keyboardOpen&&!mappingsOpen&&!commandPending&&!failureShown;lookButton.setEnabled(ready);lookMenuButton.setEnabled(ready);}
    private void changeMouseLook(boolean enabled){if(enabled&&(!gameInputActive()||display.relative==null||!runtime.alive())){display.input.setMouseLook(false);updateLookControls();Toast.makeText(this,"Mouse look unavailable; reopen the display after client input connects",Toast.LENGTH_SHORT).show();return;}display.input.setMouseLook(enabled);}
    private void mouseLookChanged(boolean enabled){
        display.mousePositionKnown=false;if(!enabled)display.releaseLookCapture();if(lookButton==null)return;
        lookButton.setText(enabled?"Look on":"Look off");lookButton.setContentDescription(enabled?"Mouse look on. Tap to disable mouse look.":"Mouse look off. Tap to enable mouse look.");lookButton.setSelected(enabled);
        handler.removeCallbacks(hideLayer);layerBanner.animate().cancel();layerBanner.setText(enabled?"Mouse look on":"Mouse look off");layerBanner.setAlpha(hasWindowFocus()?1f:0f);
        handler.postDelayed(hideLayer,1500);if(enabled){display.requestFocus();display.captureMouseIfPresent();}
    }
    private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private GradientDrawable panelBackground(int color){GradientDrawable background=new GradientDrawable();background.setColor(color);background.setCornerRadius(dp(16));return background;}
    private Button addMenuButton(String title,View.OnClickListener action){Button button=new Button(this);button.setText(title);button.setAllCaps(false);button.setTextColor(Color.WHITE);button.setMinHeight(dp(48));button.setBackground(new RippleDrawable(ColorStateList.valueOf(0x44ffffff),panelBackground(0x18ffffff),null));button.setOnClickListener(action);LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(-1,dp(48));params.topMargin=dp(4);menu.addView(button,params);return button;}
    private void immersive(){
        if(Build.VERSION.SDK_INT>=30){
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController insets=getWindow().getInsetsController();
            if(insets!=null){insets.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);insets.hide(WindowInsets.Type.systemBars());}
        }else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY|View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_LAYOUT_STABLE|View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN|View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }
    private boolean gameInputActive(){return hasWindowFocus()&&!menuOpen&&!keyboardOpen&&!mappingsOpen&&!commandPending&&!failureShown&&!controlsDragging;}
    private void updateSecondLabel() {
        if(secondButton==null)return;
        String title="Second screen · "+secondScreen.status();
        if(!title.contentEquals(secondButton.getText()))secondButton.setText(title);
    }
    private void applySecondScreen() {
        boolean enabled=secondOptions.enabled(),dark=secondOptions.dark();
        int start=secondOptions.startPage();
        boolean redraw=secondScreen.showing() && (dark!=secondDark||start!=secondStart);
        secondDark=dark;secondStart=start;
        secondScreen.setEnabled(enabled);
        if(enabled&&redraw)secondScreen.rebuild();
        updateSecondLabel();
    }
    private void setMenuOpen(boolean open){
        if(open){
            if(companionInput!=null)companionInput.cancel();
            updateSecondLabel();
        }
        menuOpen=open;menuLayer.setVisibility(open?View.VISIBLE:View.GONE);
        gear.setContentDescription((open?"Close client controls":"Open client controls")+". Drag to move.");gear.setAlpha(open?1f:.78f);
        if(controller!=null)controller.capture(gameInputActive());
        if(open){cancelCommand();display.releasePointerCapture();menu.getChildAt(0).requestFocus();}else display.requestFocus();
    }
    private void fallbackPresentation(String reason){
        if(!nativeActive)return;nativeActive=false;presentationFallback=reason;
        if(nativeDisplay!=null){nativeDisplay.close();nativeDisplay.setVisibility(View.GONE);}
        display.resize(display.frameWidth,display.frameHeight);
        display.send(r->r.request(false));display.invalidate();
        Toast.makeText(this,"Using current display: "+reason,Toast.LENGTH_LONG).show();
    }
    private void controllerDialog(){
        mappingsOpen=true;controller.capture(false);display.input.releaseAll();
        new ControllerDialog(this,controller,()->{mappingsOpen=false;controller.capture(gameInputActive());}).show();
    }
    private void classicNpcs(){
        sendGameCommand(GameCommand.classicNpcs(),"Typed #tim · check the game’s response");
    }
    private void viewport(boolean full){
        try {
            JSONObject launch=runtime.state().optJSONObject("launch");
            if(launch==null||!"client".equals(launch.optString("mode"))||!runtime.alive())
                throw new IllegalArgumentException("Enter the RoF2 game before changing its viewport");
            String resolution=launch.optString("resolution");
            String command=full?GameCommand.fullViewport(resolution):GameCommand.stoneViewport(resolution);
            sendGameCommand(GameCommand.chat(command),"Typed "+command+" · check the game’s response");
        }catch(Exception error){Toast.makeText(this,error.getMessage(),Toast.LENGTH_LONG).show();}
    }
    private void sendGameCommand(java.util.List<GameCommand.Stroke> steps,String message){
        final int generation=++commandGeneration;commandPending=true;setMenuOpen(false);controller.capture(false);display.input.releaseAll();
        for(GameCommand.Stroke step:steps)handler.postDelayed(()->{
            if(generation!=commandGeneration)return;
            if(isFinishing()||!hasWindowFocus()||menuOpen){cancelCommand();return;}
            display.input.key("command:"+step.symbol,step.symbol,step.down);
        },step.delay);
        handler.postDelayed(()->{
            if(generation!=commandGeneration)return;
            commandPending=false;controller.capture(gameInputActive());
            Toast.makeText(this,message,Toast.LENGTH_SHORT).show();
        },steps.get(steps.size()-1).delay+100);
    }
    private void cancelCommand(){commandGeneration++;commandPending=false;if(display!=null)display.input.releaseAll();}
    private void textDialog() {
        keyboardOpen=true;setMenuOpen(false);controller.capture(false);display.input.releaseAll();
        EditText text=new EditText(this);text.setSingleLine(true);text.setHint("Type into the focused client field");
        text.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4096)});
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Client keyboard").setView(text)
            .setPositiveButton("Type",(d,w)->display.input.text(text.getText().toString(),false))
            .setNeutralButton("Send + Enter",(d,w)->display.input.text(text.getText().toString(),true))
            .setNegativeButton("Cancel",null).create();
        dialog.setOnDismissListener(d->{keyboardOpen=false;display.requestFocus();immersive();controller.capture(gameInputActive());});dialog.show();
        text.requestFocus();dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE);
    }
    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if(gameInputActive()&&controller!=null&&controller.key(event))return true;
        if(display!=null&&gameInputActive()&&event.getKeyCode()!=KeyEvent.KEYCODE_BACK&&
                (event.getSource()&InputDevice.SOURCE_KEYBOARD)==InputDevice.SOURCE_KEYBOARD) {
            int symbol=physicalSymbol(event);
            if(symbol!=0&&(event.getAction()==KeyEvent.ACTION_DOWN||event.getAction()==KeyEvent.ACTION_UP)) {
                display.input.key("physical:"+event.getKeyCode(),symbol,event.getAction()==KeyEvent.ACTION_DOWN);return true;
            }
        }
        return super.dispatchKeyEvent(event);
    }
    static int physicalSymbol(KeyEvent event) {
        switch(event.getKeyCode()) {
            case KeyEvent.KEYCODE_ENTER:return 0xff0d;case KeyEvent.KEYCODE_ESCAPE:return 0xff1b;case KeyEvent.KEYCODE_TAB:return 0xff09;case KeyEvent.KEYCODE_DEL:return 0xff08;
            case KeyEvent.KEYCODE_DPAD_LEFT:return 0xff51;case KeyEvent.KEYCODE_DPAD_UP:return 0xff52;case KeyEvent.KEYCODE_DPAD_RIGHT:return 0xff53;case KeyEvent.KEYCODE_DPAD_DOWN:return 0xff54;
            case KeyEvent.KEYCODE_SHIFT_LEFT:return 0xffe1;case KeyEvent.KEYCODE_SHIFT_RIGHT:return 0xffe2;case KeyEvent.KEYCODE_CTRL_LEFT:return 0xffe3;case KeyEvent.KEYCODE_CTRL_RIGHT:return 0xffe4;
            case KeyEvent.KEYCODE_ALT_LEFT:return 0xffe9;case KeyEvent.KEYCODE_ALT_RIGHT:return 0xffea;
            case KeyEvent.KEYCODE_MOVE_HOME:return 0xff50;case KeyEvent.KEYCODE_MOVE_END:return 0xff57;case KeyEvent.KEYCODE_PAGE_UP:return 0xff55;case KeyEvent.KEYCODE_PAGE_DOWN:return 0xff56;case KeyEvent.KEYCODE_INSERT:return 0xff63;case KeyEvent.KEYCODE_FORWARD_DEL:return 0xffff;
        }
        if(event.getKeyCode()>=KeyEvent.KEYCODE_F1&&event.getKeyCode()<=KeyEvent.KEYCODE_F12)return 0xffbe+event.getKeyCode()-KeyEvent.KEYCODE_F1;
        // Ignore Ctrl/Alt when resolving the symbol; modifiers are sent separately.
        int code=event.getUnicodeChar(event.getMetaState()&(KeyEvent.META_SHIFT_ON|KeyEvent.META_CAPS_LOCK_ON));
        return code<=255?code:code<=0x10ffff?0x01000000|code:0;
    }
    @Override public boolean dispatchGenericMotionEvent(MotionEvent event){return gameInputActive()&&controller!=null&&controller.motion(event)||super.dispatchGenericMotionEvent(event);}
    @Override public void onBackPressed(){if(display.hasPointerCapture()){display.releasePointerCapture();setMenuOpen(true);return;}if(menuOpen)setMenuOpen(false);else super.onBackPressed();}
    @Override public void onWindowFocusChanged(boolean focus){super.onWindowFocusChanged(focus);if(focus&&!keyboardOpen)immersive();if(!focus){cancelControlsGesture();if(companionInput!=null)companionInput.cancel();}if(controller!=null)controller.capture(gameInputActive());if(!focus&&display!=null){cancelCommand();}}
    @Override protected void onSaveInstanceState(Bundle out){
        super.onSaveInstanceState(out);
        if(secondArt!=null)secondArt.save(out);
    }
    @Override protected void onActivityResult(int request,int result,android.content.Intent data){
        if(secondArt!=null&&secondArt.result(request,result,data))return;
        super.onActivityResult(request,result,data);
    }
    @Override protected void onResume(){
        super.onResume();
        if(secondScreen!=null) {
            applySecondScreen();
            secondScreen.setRunning(runtime.alive() && !failureShown);
            secondScreen.resume();
        }
    }
    @Override protected void onPause(){
        if(secondScreen!=null)secondScreen.pause();
        if(companionInput!=null)companionInput.cancel();
        cancelControlsGesture();cancelCommand();if(controller!=null)controller.capture(false);if(display!=null)display.input.releaseAll();super.onPause();}
    @Override protected void onDestroy(){
        if(secondArt!=null)secondArt.close();
        if(secondScreen!=null)secondScreen.close();
        cancelCommand();handler.removeCallbacksAndMessages(null);if(layerBanner!=null)layerBanner.animate().cancel();if(controller!=null)controller.close();if(nativeDisplay!=null)nativeDisplay.close();if(display!=null)display.close();if(profileLease!=null){profileLease.close();profileLease=null;}super.onDestroy();}

    private CompanionGame companionInput;
    CompanionGame companionGame() {
        if (companionInput == null) {
            companionInput = new CompanionGame(runtime.server.profiles.current(),runtime.server.profiles.activeFamily(),display.input) {
                @Override boolean ready() {
                    return gameInputActive() && !isFinishing() && !isDestroyed() && runtime.alive()
                        && display.connection != null && !display.closed && displayError == null;
                }
                @Override String move(JSONObject request) throws Exception {
                    // The UI snapshots are local. Only a session-bound pair of slot IDs
                    // crosses the authenticated runtime boundary. No user-set quantity.
                    JSONObject args=new JSONObject().put("__profile",profile)
                            .put("request_id",java.util.UUID.randomUUID().toString().replace("-",""));
                    for(String key:new String[]{"character","profile","inventory_key","move_session","from_slot","to_slot"})
                        args.put(key,request.get(key));
                    JSONObject reply=runtime.server.request("companion_move",args,8500);
                    if(!reply.optBoolean("ok"))throw new java.io.IOException("Move result unavailable");
                    return reply.getJSONObject("result").getString("message");
                }
                @Override int width() { return display.frameWidth; }
                @Override int height() { return display.frameHeight; }
                @Override void capture(Bitmap image, java.util.function.Consumer<Boolean> callback) {
                    if (nativeActive) {
                        copySurface(nativeDisplay, image, ok -> callback.accept(ok && nativeActive));
                    } else {
                        boolean copied;
                        synchronized(display.pixelsLock) {
                            copied = display.companionFrameReady && copyBitmap(display.bitmap, image);
                        }
                        callback.accept(copied);
                    }
                }
            };
        }
        return companionInput;
    }

    private final class ClientView extends View implements RfbConnection.Screen {
        private final Object pixelsLock=new Object();
        private Bitmap bitmap;
        private volatile boolean companionFrameReady;
        private int[] copyBuffer=new int[0];
        private long measuredAt=System.nanoTime();
        private double displayRate;
        private String displayCost="";
        private volatile int frameWidth=800,frameHeight=600;
        private final Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
        private final RectF bounds=new RectF();
        private final ExecutorService writer=Executors.newSingleThreadExecutor();
        private volatile LocalSocket socket;
        private volatile RfbConnection connection;
        private volatile LocalSocket inputSocket;
        private volatile RelativeInput relative;
        private volatile PointerPacketTrace pointerTrace;
        private volatile boolean closed;
        private boolean mousePositionKnown;
        private boolean releasingLookCapture;
        private float mouseX,mouseY;
        final DisplayInput input=new DisplayInput(new DisplayInput.Sink(){
            public void key(int sym,boolean down){send(r->r.key(sym,down));}
            public void pointer(int x,int y,int buttons){if(!sendRelative(0,x,y,buttons))send(r->r.pointer(x,y,buttons));}
            public boolean relative(int dx,int dy,int buttons){return sendRelative(1,dx,dy,buttons);}
            public boolean buttons(int buttons){return sendRelative(2,0,0,buttons);}
            public void mouseLook(boolean enabled){mouseLookChanged(enabled);}
        },runtime.server.profiles.activeFamily());
        interface Send {void write(RfbConnection connection)throws IOException;}
        ClientView(){super(ClientActivity.this);setFocusable(true);setFocusableInTouchMode(true);}
        void send(Send send){if(!closed)writer.execute(()->{try{RfbConnection r=connection;if(r!=null)send.write(r);}catch(IOException e){failure(e);}});}
        boolean sendRelative(int type,int x,int y,int mask){
            if(closed||relative==null)return false;
            final long queued=android.os.SystemClock.uptimeMillis();
            writer.execute(()->{try{RelativeInput target=relative;if(target!=null){target.send(type,x,y,mask);PointerPacketTrace trace=pointerTrace;if(trace!=null)trace.sent(queued,android.os.SystemClock.uptimeMillis(),System.currentTimeMillis(),type,x,y,mask);}}catch(IOException e){closeInput();post(()->Toast.makeText(ClientActivity.this,"Relative input disconnected; reopen the display to restore mouse look",Toast.LENGTH_LONG).show());}});return true;
        }
        void closeInput(){relative=null;PointerPacketTrace trace=pointerTrace;pointerTrace=null;if(trace!=null)trace.close();try{if(inputSocket!=null)inputSocket.close();}catch(IOException ignored){}inputSocket=null;post(()->{input.setMouseLook(false);updateLookControls();});}
        void connect(){new Thread(()->{
            try {
                LocalSocket local=new LocalSocket();socket=local;
                if(closed)return;
                File displayPath=new File(profileRun,"display.sock");ClientTransientPaths.validateSocket(displayPath);
                local.connect(new LocalSocketAddress(displayPath.getPath(),LocalSocketAddress.Namespace.FILESYSTEM));
                local.setSoTimeout(15000);
                RfbConnection r=new RfbConnection(local.getInputStream(),local.getOutputStream(),this);boolean frames=!nativeActive;r.handshake(frames);
                local.setSoTimeout(0);connection=r;
                try{
                    LocalSocket control=new LocalSocket();inputSocket=control;
                    File inputPath=new File(profileRun,"input.sock");ClientTransientPaths.validateSocket(inputPath);
                    control.connect(new LocalSocketAddress(inputPath.getPath(),LocalSocketAddress.Namespace.FILESYSTEM));control.setSoTimeout(3000);
                    RelativeInput channel=new RelativeInput(control.getInputStream(),control.getOutputStream());control.setSoTimeout(0);
                    if(runtime.server.profiles.activeFamily().equals("takp"))pointerTrace=new PointerPacketTrace(new File(profileWork,"logs/client-pointer-packets.log"));
                    relative=channel;
                }catch(IOException inputError){closeInput();RuntimeManager.recordFailure(profileWork,"client_relative_input",inputError);}
                // A native failure can happen during the input-only handshake.
                if(!frames&&!nativeActive){resize(r.width,r.height);r.request(false);}
                while(!closed)r.readUpdate();
            }catch(IOException e){if(!closed)failure(e);}
            finally {closeInput();try{if(socket!=null)socket.close();}catch(IOException ignored){}connection=null;}
        },"TRASC client display").start();}
        void failure(Exception error){if(closed)return;RuntimeManager.recordFailure(profileWork,"client_display",error);post(()->{displayError="Display disconnected: "+error.getMessage()+" · Return to Launcher to reconnect";if(!isDestroyed()){status.setText(displayError);setMenuOpen(true);}});}
        @Override public void resize(int w,int h){frameWidth=w;frameHeight=h;synchronized(pixelsLock){companionFrameReady=false;if(!nativeActive)bitmap=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);}post(()->{input.size(w,h);arrangeSurface();});}
        void arrangeSurface(){
            if(!nativeActive||nativeDisplay==null||getWidth()==0||getHeight()==0)return;
            float scale=Math.min((float)getWidth()/frameWidth,(float)getHeight()/frameHeight);
            int w=Math.round(frameWidth*scale),h=Math.round(frameHeight*scale);bounds.set((getWidth()-w)/2f,(getHeight()-h)/2f,(getWidth()+w)/2f,(getHeight()+h)/2f);
            android.view.ViewGroup.LayoutParams old=nativeDisplay.getLayoutParams();
            if(old.width!=w||old.height!=h)nativeDisplay.setLayoutParams(new FrameLayout.LayoutParams(w,h,Gravity.CENTER));
        }
        @Override protected void onSizeChanged(int w,int h,int oldw,int oldh){super.onSizeChanged(w,h,oldw,oldh);arrangeSurface();}
        @Override public void pixels(int x,int y,int w,int h,int[] colors){synchronized(pixelsLock){bitmap.setPixels(colors,0,w,x,y,w,h);}}
        @Override public void copy(int x,int y,int w,int h,int sx,int sy){synchronized(pixelsLock){if(copyBuffer.length<w*h)copyBuffer=new int[w*h];bitmap.getPixels(copyBuffer,0,w,sx,sy,w,h);bitmap.setPixels(copyBuffer,0,w,x,y,w,h);}}
        @Override public void updated(){companionFrameReady=true;postInvalidateOnAnimation();}
        @Override protected void onDraw(Canvas canvas) {
            if(nativeActive)return;
            long started=System.nanoTime();
            canvas.drawColor(Color.BLACK);
            synchronized(pixelsLock){if(bitmap!=null){float scale=Math.min((float)getWidth()/bitmap.getWidth(),(float)getHeight()/bitmap.getHeight());float w=bitmap.getWidth()*scale,h=bitmap.getHeight()*scale;bounds.set((getWidth()-w)/2,(getHeight()-h)/2,(getWidth()+w)/2,(getHeight()+h)/2);canvas.drawBitmap(bitmap,null,bounds,paint);}}
            RfbConnection r=connection;if(r!=null)r.stats.drawn(System.nanoTime()-started);
        }
        String measure(JSONObject launch) {
            RfbConnection r=connection;if(r==null||closed)return "";
            JSONObject wine=launch==null?null:launch.optJSONObject("wine_present");
            boolean fresh=wine!=null&&System.currentTimeMillis()/1000.0-wine.optDouble("sampled_at",0)<5;
            long now=System.nanoTime();
            if(now-measuredAt>=TimeUnit.SECONDS.toNanos(5)) {
                measuredAt=now;double[] sample=r.stats.sample(now);
                if(sample!=null)try {
                    displayRate=sample[2];
                    JSONObject info=new JSONObject().put("created_utc",java.time.Instant.now().toString());
                    info.put("presentation_active",nativeActive?"native_surface":"rfb").put("presentation_fallback",presentationFallback);
                    if(nativeActive&&nativeDisplay!=null){JSONObject surface=nativeDisplay.sample(now);info.put("native_surface",surface);displayRate=surface.optDouble("surface_posts_per_second");displayCost=String.format(java.util.Locale.ROOT,"\nCapture %.2f ms · copy %.2f ms · Surface wait/post %.2f ms",surface.optDouble("capture_ms_per_frame"),surface.optDouble("native_copy_ms_per_frame"),surface.optDouble("surface_lock_ms_per_frame")+surface.optDouble("surface_post_ms_per_frame"));}
                    info.put("view_width",getWidth()).put("view_height",getHeight()).put("controls_open",menuOpen).put("keyboard_open",keyboardOpen).put("window_focused",hasWindowFocus());
                    // Read Android's reported state; no scheduling/power policy changes.
                    PowerManager power=getSystemService(PowerManager.class);
                    try{if(power!=null){info.put("power_save",power.isPowerSaveMode());if(Build.VERSION.SDK_INT>=29)info.put("thermal_status",power.getCurrentThermalStatus());}}catch(RuntimeException unavailable){info.put("power_state_unavailable",true);}
                    String[] keys={"window_seconds","rfb_updates_per_second","new_bitmap_draws_per_second","receive_ms_per_update","decode_apply_ms_per_update","canvas_submit_ms_per_draw","raw_pixels_per_second","last_update_age_seconds","pixel_conversion_ms_per_update","bitmap_apply_ms_per_update","raw_bytes_per_second"};
                    for(int i=0;i<keys.length;i++)info.put(keys[i],sample[i]);
                    if(!nativeActive)displayCost=String.format(java.util.Locale.ROOT,"\nConvert %.2f ms · Bitmap %.2f ms · Canvas submit %.2f ms",sample[8],sample[9],sample[5]);
                    if(fresh)info.put("wine_present",wine);
                    if(launch!=null)info.put("graphics_threading",launch.optString("graphics_threading_observed","unknown"))
                        .put("graphics_threading_requested",launch.optString("graphics_threading","multi"))
                        .put("mesa_glthread_observed",launch.optBoolean("mesa_glthread_observed",false))
                        .put("graphics_backend",launch.optString("graphics_backend"))
                        .put("cpu_affinity",launch.optString("cpu_affinity")).put("game_fullscreen",launch.optBoolean("fullscreen")).put("display_target_fps",launch.optInt("display_target_fps",30));
                    String line=info.toString()+"\n";
                    writer.execute(()->{
                        try {
                            File log=new File(profileWork,"logs/client-presentation.log");
                            if(log.length()>1024*1024)java.nio.file.Files.move(log.toPath(),new File(log.getParentFile(),"client-presentation.overflow.log").toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                            try(FileOutputStream out=new FileOutputStream(log,true)){out.write(line.getBytes(java.nio.charset.StandardCharsets.UTF_8));}
                        }catch(IOException error){android.util.Log.w("TRASC","Could not record display measurements",error);}
                    });
                }catch(org.json.JSONException ignored){}
            }
            if(launch!=null&&launch.optString("graphics_backend").equals("turnip")) return String.format(java.util.Locale.ROOT," · DXVK HUD "+(launch.optBoolean("dxvk_hud",true)?"on":"off")+" · %s %.1f/s",nativeActive?"Native Surface":"Current display",displayRate)+displayCost;
            return String.format(java.util.Locale.ROOT," · Wine %s/s · Display %.1f/s",fresh?String.format(java.util.Locale.ROOT,"%.1f",wine.optDouble("per_second")):"—",displayRate)+displayCost;
        }
        private boolean position(MotionEvent event) {
            if((bitmap==null&&!nativeActive)||bounds.width()==0||!bounds.contains(event.getX(),event.getY()))return false;
            input.position((event.getX()-bounds.left)*frameWidth/bounds.width(),(event.getY()-bounds.top)*frameHeight/bounds.height());return true;
        }
        @Override public boolean onTouchEvent(MotionEvent event) {
            if(!gameInputActive())return true;
            boolean mouse=event.isFromSource(InputDevice.SOURCE_MOUSE);
            if(event.getActionMasked()==MotionEvent.ACTION_CANCEL){input.releaseAll();return true;}
            if(input.mouseLookEnabled()){
                if(mouse){lookMouse(event);return true;}
                if(event.getActionMasked()==MotionEvent.ACTION_POINTER_UP||event.getActionMasked()==MotionEvent.ACTION_POINTER_DOWN){input.lookTouchUp();return true;}
                if(event.getActionMasked()==MotionEvent.ACTION_UP){input.lookTouchUp();performClick();return true;}
                if(bounds.width()==0||bounds.height()==0)return true;
                float x=(event.getX()-bounds.left)*frameWidth/bounds.width(),y=(event.getY()-bounds.top)*frameHeight/bounds.height();
                if(event.getActionMasked()==MotionEvent.ACTION_DOWN){requestFocus();input.lookTouchDown(x,y);}else if(event.getActionMasked()==MotionEvent.ACTION_MOVE)input.lookTouchMove(x,y);
                return true;
            }
            if(event.getActionMasked()==MotionEvent.ACTION_UP){input.mouse("touch",1,false);if(mouse)mouseButtons(event);performClick();return true;}
            if(!position(event))return true;
            if(mouse)mouseButtons(event);else if(event.getActionMasked()==MotionEvent.ACTION_DOWN){requestFocus();input.mouse("touch",1,true);}
            return true;
        }
        private void mouseButtons(MotionEvent event){int mask=event.getButtonState();input.mouse("mouse-left",1,(mask&MotionEvent.BUTTON_PRIMARY)!=0);input.mouse("mouse-right",4,(mask&MotionEvent.BUTTON_SECONDARY)!=0);input.mouse("mouse-middle",2,(mask&MotionEvent.BUTTON_TERTIARY)!=0);}
        void captureMouseIfPresent(){for(int id:InputDevice.getDeviceIds()){InputDevice device=InputDevice.getDevice(id);if(device!=null&&device.supportsSource(InputDevice.SOURCE_MOUSE)){requestPointerCapture();return;}}}
        void releaseLookCapture(){if(hasPointerCapture()){releasingLookCapture=true;releasePointerCapture();}}
        private void lookMouse(MotionEvent event){
            if(!hasPointerCapture())requestPointerCapture();
            if(mousePositionKnown)input.move((event.getX()-mouseX)*frameWidth/Math.max(1,getWidth()),(event.getY()-mouseY)*frameHeight/Math.max(1,getHeight()));
            mouseX=event.getX();mouseY=event.getY();mousePositionKnown=true;mouseButtons(event);
            if(event.getActionMasked()==MotionEvent.ACTION_SCROLL)input.wheel(Math.round(event.getAxisValue(MotionEvent.AXIS_VSCROLL)));
        }
        @Override public boolean onGenericMotionEvent(MotionEvent event) {
            if(!gameInputActive())return true;
            if(event.isFromSource(InputDevice.SOURCE_MOUSE)){if(input.mouseLookEnabled()){lookMouse(event);return true;}position(event);mouseButtons(event);if(event.getAction()==MotionEvent.ACTION_SCROLL)input.wheel(Math.round(event.getAxisValue(MotionEvent.AXIS_VSCROLL)));return true;}
            return super.onGenericMotionEvent(event);
        }
        @Override public boolean onCapturedPointerEvent(MotionEvent event){
            if(!gameInputActive()){releasePointerCapture();return true;}
            input.move(event.getX()*frameWidth/Math.max(1,getWidth()),event.getY()*frameHeight/Math.max(1,getHeight()));
            mouseButtons(event);if(event.getActionMasked()==MotionEvent.ACTION_SCROLL)input.wheel(Math.round(event.getAxisValue(MotionEvent.AXIS_VSCROLL)));return true;
        }
        @Override public void onPointerCaptureChange(boolean captured){super.onPointerCaptureChange(captured);mousePositionKnown=false;if(captured)releasingLookCapture=false;else if(releasingLookCapture){releasingLookCapture=false;input.setMouseLook(false);}else input.releaseAll();}
        @Override public boolean performClick(){super.performClick();return true;}
        private void closeSocket(){closeInput();try{if(socket!=null)socket.close();}catch(IOException ignored){}}
        void close(){input.releaseAll();closed=true;writer.execute(this::closeSocket);writer.shutdown();handler.postDelayed(this::closeSocket,250);}
    }
}
