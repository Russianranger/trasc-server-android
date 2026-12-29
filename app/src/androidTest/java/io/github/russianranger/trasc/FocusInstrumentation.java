package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.ViewGroup;
import android.webkit.WebView;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Run on an empty emulator. No game runtime or user files are needed. */
public final class FocusInstrumentation extends Instrumentation {
    private Activity activity;
    private WebView web;

    private String upgradePhase;
    @Override public void onCreate(Bundle arguments){
        super.onCreate(arguments);
        upgradePhase=arguments == null ? null : arguments.getString("upgradePhase");
        start();
    }

    private String js(String script)throws Exception {
        ArrayBlockingQueue<String> reply=new ArrayBlockingQueue<>(1);
        runOnMainSync(()->web.evaluateJavascript(script,reply::offer));
        String value=reply.poll(10,TimeUnit.SECONDS);
        if(value==null)throw new AssertionError("WebView did not reply");
        return value;
    }
    private void await(String condition)throws Exception {
        long deadline=SystemClock.uptimeMillis()+30000;
        do {
            if("true".equals(js("Boolean("+condition+")")))return;
            SystemClock.sleep(100);
        }while(SystemClock.uptimeMillis()<deadline);
        String state=js("({ready:document.readyState,focused:document.hasFocus(),active:document.activeElement?.id,"+
            "menu:typeof window.launcherMenuController,guide:typeof window.openGuidedSetup,"+
            "scene:document.body?.dataset.scene,profile:document.body?.dataset.profile,"+
            "status:document.getElementById('runtime-status')?.textContent,"+
            "visible:document.body?.innerText.slice(0,300),ua:navigator.userAgent})");
        throw new AssertionError("Timed out waiting for "+condition+" "+state);
    }
    private boolean motion(float y){
        MotionEvent.PointerProperties pointer=new MotionEvent.PointerProperties();
        pointer.id=0;
        MotionEvent.PointerCoords axes=new MotionEvent.PointerCoords();
        axes.setAxisValue(MotionEvent.AXIS_Y,y);
        long now=SystemClock.uptimeMillis();
        MotionEvent event=MotionEvent.obtain(now,now,MotionEvent.ACTION_MOVE,1,
            new MotionEvent.PointerProperties[]{pointer},new MotionEvent.PointerCoords[]{axes},
            0,0,1,1,42,0,InputDevice.SOURCE_JOYSTICK,0);
        try{return activity.dispatchGenericMotionEvent(event);}finally{event.recycle();}
    }
    private void step(float y,String target)throws Exception {
        boolean[] consumed=new boolean[1];
        runOnMainSync(()->consumed[0]=motion(y)&motion(0));
        if(!consumed[0])throw new AssertionError("Joystick reached Android fallback");
        await("document.activeElement.id==='"+target+"' && document.querySelectorAll('.controller-menu-focus').length===1"+
              " && document.activeElement.matches('.controller-menu-focus') && guidedSetupState().mode==='existing'");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try {
            if("sd-storage".equals(upgradePhase)){
                SdFolderTest.verify(getTargetContext());
                result.putString("stream","PASS SD folder access, export, link and restore");
                finish(Activity.RESULT_OK,result);return;
            }
            if(upgradePhase!=null) {
                result.putString("stream",WorldUpgradeTest.run(this,upgradePhase));
                finish(Activity.RESULT_OK,result);
                return;
            }
            activity=startActivitySync(new Intent(getTargetContext(),MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            runOnMainSync(()->web=(WebView)((ViewGroup)activity.findViewById(android.R.id.content)).getChildAt(0));
            // The window can be active before the WebView has focus. Request
            // native focus before testing the DOM, just as menu input does.
            await("window.launcherMenuController && window.openGuidedSetup && document.readyState==='complete'");
            setInTouchMode(false);
            boolean[] focused=new boolean[1];
            long focusDeadline=SystemClock.uptimeMillis()+5000;
            do {
                runOnMainSync(()->{
                    web.requestFocus();
                    focused[0]=web.hasWindowFocus() && web.hasFocus() && !web.getDefaultFocusHighlightEnabled();
                });
                if(!focused[0])SystemClock.sleep(100);
            } while(!focused[0] && SystemClock.uptimeMillis()<focusDeadline);
            if(!focused[0])throw new AssertionError("Expected a focusable WebView without a full-window highlight");
            // Enter Setup directly so navigation is independent of the landing
            // page shown by the runtime on fresh versus configured profiles.
            js("window.openGuidedSetup('existing')");
            await("document.getElementById('setup-mode-existing')?.offsetWidth && window.guidedSetupState?.().mode==='existing'");
            js("document.getElementById('setup-mode-existing').focus()");
            step(1,"setup-mode-restore");
            SystemClock.sleep(650);
            if(!"true".equals(js("document.activeElement.id==='setup-mode-restore'")))throw new AssertionError("Stick kept scrolling after release");
            step(-1,"setup-mode-existing");
            js("const guideHelp=document.querySelector('#setup-guide [data-guide-topic=first-setup]');guideHelp.focus();guideHelp.click()");
            await("$('user-guide').open && $('user-guide-heading').textContent==='Choose a setup path'");
            runOnMainSync(activity::onBackPressed);
            await("!$('user-guide').open && document.activeElement===document.querySelector('#setup-guide [data-guide-topic=first-setup]') && currentTab==='setup' && guidedSetupState().mode==='existing'");
            js("document.getElementById('setup-opcodes').click()");
            await("document.getElementById('opcode-panel')?.open && document.getElementById('opcode-scan')?.offsetWidth");
            js("tab('second-screen')");
            await("!$('second-enabled').disabled && $('second-enabled').getAttribute('aria-checked')==='false'");
            js("$('second-enabled').click();$('second-dark').click();$('second-start').value='inventory';$('second-start').dispatchEvent(new Event('change'))");
            await("$('second-status').textContent.startsWith('Saved.') && $('second-start').value==='inventory'");
            js("tab('theme');tab('second-screen')");
            await("!$('second-enabled').disabled && $('second-start').value==='inventory' && $('second-dark').getAttribute('aria-pressed')==='true'");
            js("$('second-enabled').click();$('second-stone').click();$('second-start').value='last';$('second-start').dispatchEvent(new Event('change'))");
            await("$('second-status').textContent.startsWith('Saved.') && !$('second-enabled').disabled && $('second-enabled').getAttribute('aria-checked')==='false'");
            WorldTemplateTest.run(getTargetContext());
            CompanionDisplayTest.run(this,activity);
            CompanionMapViewTest.run(this,activity);
            CompanionEmblemTest.run(this,activity);
            CompanionMirrorInstrumentation.check(this,activity);
            CompanionClassViewTest.run(this,activity);
            CompanionBagsTest.run(this,activity);
            CompanionMoveTest.run(this,activity);
            CompanionActionsTest.run(this,activity);
            CompanionPanelTest.run(this,activity);
            CompanionFocusTest.run(this,activity);
            result.putString("stream","PASS launcher stick and WebView focus, secondary display and companion controls");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable error){
            result.putString("stream",android.util.Log.getStackTraceString(error));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
