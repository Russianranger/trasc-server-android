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

    @Override public void onCreate(Bundle arguments){super.onCreate(arguments);start();}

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
        throw new AssertionError("Timed out waiting for "+condition+" (focus "+js("document.activeElement.id")+")");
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
            activity=startActivitySync(new Intent(getTargetContext(),MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            runOnMainSync(()->web=(WebView)((ViewGroup)activity.findViewById(android.R.id.content)).getChildAt(0));
            await("window.launcherMenuController && window.lastNative!==null && document.getElementById('welcome-existing')?.offsetWidth && !document.getElementById('welcome-existing').disabled && document.hasFocus()");
            js("document.getElementById('welcome-existing').click()");
            await("document.getElementById('setup-mode-existing')?.offsetWidth && window.guidedSetupState?.().mode==='existing'");
            setInTouchMode(false);
            boolean[] focused=new boolean[1];
            runOnMainSync(()->focused[0]=web.requestFocus() && web.hasFocus() && !web.getDefaultFocusHighlightEnabled());
            if(!focused[0])throw new AssertionError("Expected a focusable WebView without a full-window highlight");
            js("document.getElementById('setup-mode-existing').focus()");
            step(1,"setup-mode-restore");
            SystemClock.sleep(650);
            if(!"true".equals(js("document.activeElement.id==='setup-mode-restore'")))throw new AssertionError("Stick kept scrolling after release");
            step(-1,"setup-mode-existing");
            result.putString("stream","PASS launcher stick and WebView focus");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable error){
            result.putString("stream",android.util.Log.getStackTraceString(error));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
