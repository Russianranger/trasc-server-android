package io.github.russianranger.trasc;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;

/** A touchable crop of the current Wine display. Draw and touch always use the same transform. */
final class CompanionMirror extends View {
    private final CompanionGame game;
    private final CompanionViewport viewport = new CompanionViewport();
    private final SharedPreferences crops;
    private final String prefix;
    private final RectF bounds = new RectF();
    private final Paint imagePaint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final Paint notice = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int slop;
    private Bitmap frame, spare;
    private boolean active, armed, touching, dragging, pinching;
    private float downX, downY, pinchX, pinchY, distance;
    private long lastCapture, lastTouch;
    private int generation, frameWidth, frameHeight;
    private Runnable listener;
    private CompanionFocus focus;
    private java.util.function.Consumer<String> info;
    private final Paint guide=new Paint(Paint.ANTI_ALIAS_FLAG);
    private float priorX,priorY,priorZoom,markerX,markerY;
    private long markerUntil;
    private boolean chooseFocus,prior;
    private final Runnable refresh = this::capture;
    private final Runnable hold = this::rightClick;

    CompanionMirror(Context context, CompanionGame game) { this(context, game, "inventory"); }
    CompanionMirror(Context context, CompanionGame game, String cropId) {
        super(context);
        this.game = game;
        crops = context.getSharedPreferences("companion-crops", Context.MODE_PRIVATE);
        prefix = game.profile + "." + cropId + ".";
        slop = ViewConfiguration.get(context).getScaledTouchSlop();
        notice.setColor(0xfff8e6bd);
        notice.setTextSize(14 * getResources().getDisplayMetrics().density);
        notice.setTextAlign(Paint.Align.CENTER);
        setContentDescription("Live game view. Tap to click, hold to right-click, drag to move. Pinch and pan with two fingers.");
        setFocusable(false);
        setDefaultFocusHighlightEnabled(false);
    }

    void setRightClickListener(Runnable callback) { listener = callback; }
    boolean rightClickArmed() { return armed; }
    private void arm(boolean enabled) {
        if (armed == enabled) return;
        armed = enabled;
        if (listener != null) listener.run();
        invalidate();
    }
    boolean toggleRightClick() { arm(!armed); return armed; }
    void inventoryMode(java.util.function.Consumer<String> message){
        info=message;
        focus=new CompanionFocus(this,this::reveal,message);
    }
    void follow(boolean enabled){focus.stop();focus.follow=enabled;}
    void watchWindow(){
        if(focus!=null&&hasFrame())focus.watch(frame);
    }
    void locate(java.io.File work,int id){
        if(focus!=null)focus.locate(work,id,hasFrame()?frame:null);
    }
    boolean sameRegion(int[] pixels,int w,int h,CompanionWindowFinder.Box b){
        if(!hasFrame()||frameWidth!=w||frameHeight!=h||touching||pinching||chooseFocus)return false;
        int diff=0,n=0;
        for(int y=b.y;y<b.y+b.h;y+=4)for(int x=b.x;x<b.x+b.w;x+=4){
            diff+=CompanionWindowFinder.distance(pixels[y*w+x],frame.getPixel(x,y));n++;
        }
        return n>0&&diff/n<55;
    }
    private void remember(){
        priorZoom=viewport.zoom();priorX=viewport.centerX();priorY=viewport.centerY();prior=true;
    }
    private void reveal(float x,float y,float w,float h,boolean item){
        if(!hasFrame()||touching||pinching||dragging||chooseFocus)return;
        float left=viewport.left()+x*(viewport.right()-viewport.left())/frameWidth;
        float top=viewport.top()+y*(viewport.bottom()-viewport.top())/frameHeight;
        float right=left+w*(viewport.right()-viewport.left())/frameWidth;
        float bottom=top+h*(viewport.bottom()-viewport.top())/frameHeight;
        if(!item&&left>=0&&top>=0&&right<=getWidth()&&bottom<=getHeight()&&
                (bottom-top)>getHeight()*.53f)return;
        remember();
        float padX=item?w*2.9f:Math.max(18,w*.12f),padY=item?h*2.2f:Math.max(16,h*.16f);
        viewport.fit(x-padX,y-padY,w+2*padX,h+2*padY);
        if(item){
            markerX=(x+w/2)/frameWidth;markerY=(y+h/2)/frameHeight;
            markerUntil=SystemClock.uptimeMillis()+2500;
            info.accept("Possible match. Check the item before tapping.");
        }else info.accept("Window in view. Tap Back to restore your crop.");
        invalidate();
    }
    void chooseArea(){
        if(!hasFrame())return;
        cancel();
        if(chooseFocus){restoreCrop();return;}
        remember();chooseFocus=true;markerUntil=0;
        viewport.restore(1,.5f,.5f);
        info.accept("Tap the bag or dialog to enlarge it. No click is sent.");
        invalidate();
    }
    boolean restoreCrop(){
        if(!prior)return false;
        cancel();chooseFocus=false;prior=false;markerUntil=0;
        viewport.restore(priorZoom,priorX,priorY);invalidate();
        return true;
    }
    private String cropKey() { return prefix + frameWidth + "x" + frameHeight + "."; }
    private void saveCrop() {
        if (frameWidth == 0 || getWidth() == 0 || getHeight() == 0) return;
        String key = cropKey();
        crops.edit().putFloat(key + "zoom", viewport.zoom()).putFloat(key + "x", viewport.centerX())
            .putFloat(key + "y", viewport.centerY()).apply();
    }
    private void changeZoom(float zoom) {
        if (frameWidth == 0) return;
        cancel();
        chooseFocus=false;prior=false;markerUntil=0;
        viewport.restore(zoom, viewport.centerX(), viewport.centerY());
        saveCrop();
        invalidate();
    }
    void zoomIn() { changeZoom(viewport.zoom() * 1.5f); }
    void zoomOut() { changeZoom(viewport.zoom() / 1.5f); }
    void resetZoom() { changeZoom(1); }
    boolean focusInventory() {
        // Optional StoneUI RoF2 720 preset from EQUI_Inventory.xml. Never assume
        // that any other skin, resolution, or a moved window is in this spot.
        if (frameWidth != 1280 || frameHeight != 720 || !hasFrame()) return false;
        cancel();
        chooseFocus=false;prior=false;markerUntil=0;
        viewport.fit(100 - 10, 50 - 10, 428 + 20, 500 + 20);
        saveCrop();
        invalidate();
        return true;
    }
    @Override protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        cancel();
        viewport.size(width, height, frameWidth, frameHeight);
    }
    private void setFrameSize(int width, int height) {
        cancel();
        chooseFocus=false;prior=false;markerUntil=0;
        frame = spare = null;
        frameWidth = width;
        frameHeight = height;
        viewport.size(getWidth(), getHeight(), width, height);
        String key = cropKey();
        viewport.restore(crops.getFloat(key + "zoom", 1), crops.getFloat(key + "x", .5f),
            crops.getFloat(key + "y", .5f));
    }

    @Override public void onVisibilityAggregated(boolean visible) {
        super.onVisibilityAggregated(visible);
        showing(visible && isAttachedToWindow());
    }
    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        showing(isShown() && getWindowVisibility() == VISIBLE);
    }
    @Override protected void onDetachedFromWindow() {
        showing(false);
        super.onDetachedFromWindow();
    }
    private void showing(boolean enabled) {
        if (active == enabled) return;
        active = enabled;
        generation++;
        removeCallbacks(refresh);
        if (enabled) post(refresh);
        else {
            cancel();
            frame = spare = null;
        }
    }
    private void unavailable() {
        if (frame != null || touching || dragging) cancel();
        frame = null;
        invalidate();
        postDelayed(refresh, 250);
    }
    private void capture() {
        if (!active) return;
        int w = game.width(), h = game.height();
        if (!game.ready() || getWidth() == 0 || getHeight() == 0 ||
            w < 1 || h < 1 || w > 4096 || h > 2160 || (long)w * h > 4194304) {
            unavailable();
            return;
        }
        if (w != frameWidth || h != frameHeight) setFrameSize(w, h);
        if (spare == null) spare = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Bitmap next = spare;
        final int ticket = generation;
        game.capture(next, ok -> {
            if (!active || ticket != generation) return;
            if (!ok || !game.ready() || w != game.width() || h != game.height()) {
                unavailable();
                return;
            }
            spare = frame;
            frame = next;
            lastCapture = SystemClock.uptimeMillis();
            if(focus!=null)focus.inspect(next);
            invalidate();
            // Only request frames on a visible mirror. Slow down between gestures.
            postDelayed(refresh, touching || lastCapture - lastTouch < 1000 ? 60 : 155);
        });
    }
    boolean hasFrame() {
        return active && frame != null && game.ready() && frameWidth == game.width() &&
            frameHeight == game.height() && SystemClock.uptimeMillis() - lastCapture < 750;
    }
    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        canvas.drawColor(0xff0c0d10);
        if (!hasFrame()) {
            String message = game.ready() ? "Waiting for a game frame…" : "Return to the game to use this view.";
            canvas.drawText(message, getWidth() * .5f, getHeight() * .5f, notice);
            return;
        }
        bounds.set(viewport.left(), viewport.top(), viewport.right(), viewport.bottom());
        canvas.drawBitmap(frame, null, bounds, imagePaint);
        if(chooseFocus){
            guide.setStyle(Paint.Style.STROKE);guide.setStrokeWidth(5);guide.setColor(0xffffdd89);
            canvas.drawRect(bounds,guide);
        }else if(SystemClock.uptimeMillis()<markerUntil){
            guide.setStyle(Paint.Style.STROKE);guide.setStrokeWidth(4);guide.setColor(0xffffdd89);
            canvas.drawCircle(bounds.left+markerX*bounds.width(),bounds.top+markerY*bounds.height(),
                    Math.min(getWidth(),getHeight())*.126f,guide);
        }
        if (!game.canPoint()) {
            canvas.drawText("Release other mouse controls to use touch.", getWidth() * .5f, getHeight() - notice.getTextSize(), notice);
        }
    }

    void cancel() {
        if(focus!=null)focus.stop();
        removeCallbacks(hold);
        if (pinching) saveCrop();
        touching = dragging = pinching = false;
        game.cancelPointer();
        arm(false);
    }
    private void rightClick() {
        if (!touching || dragging || pinching) return;
        touching = false;
        watchWindow();
        if (hasFrame() && game.click(viewport.x(downX), viewport.y(downY), true)) {
            arm(false);
            performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
        }
    }
    private void pinch(MotionEvent event, boolean first) {
        float midX = (event.getX(0) + event.getX(1)) * .5f;
        float midY = (event.getY(0) + event.getY(1)) * .5f;
        float span = (float)Math.hypot(event.getX(1) - event.getX(0), event.getY(1) - event.getY(0));
        if (!first && distance > slop && span > slop) {
            viewport.transform(pinchX, pinchY, midX, midY, span / distance);
            invalidate();
        }
        distance = span;
        pinchX = midX;
        pinchY = midY;
    }
    @Override public boolean onTouchEvent(MotionEvent event) {
        lastTouch = SystemClock.uptimeMillis();
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_CANCEL || !hasFrame() || !game.canPoint()) {
            cancel();
            return true;
        }
        float x = event.getX(), y = event.getY();
        if(chooseFocus){
            if(action==MotionEvent.ACTION_DOWN){
                downX=x;downY=y;touching=viewport.contains(x,y);
            }else if(action==MotionEvent.ACTION_POINTER_DOWN)touching=false;
            else if(action==MotionEvent.ACTION_UP){
                if(touching&&viewport.contains(x,y)){
                    int cx=viewport.x(x),cy=viewport.y(y);
                    viewport.restore(Math.max(3.6f,priorZoom),cx/(float)frameWidth,cy/(float)frameHeight);
                    chooseFocus=false;
                    info.accept("Focused here. Tap Back to return.");
                    invalidate();
                }
                touching=false;
            }
            return true;
        }
        switch (action) {
            case MotionEvent.ACTION_DOWN:
                markerUntil=0;
                if(focus!=null)focus.stop();
                downX = x;
                downY = y;
                touching = viewport.contains(x, y);
                if (touching) postDelayed(hold, ViewConfiguration.getLongPressTimeout());
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
                cancel();
                if (event.getPointerCount() == 2) {
                    pinching = true;
                    pinch(event, true);
                }
                break;
            case MotionEvent.ACTION_POINTER_UP:
                if (pinching) {
                    pinching = false;
                    saveCrop();
                }
                break;
            case MotionEvent.ACTION_MOVE:
                if (pinching && event.getPointerCount() == 2) {
                    pinch(event, false);
                    break;
                }
                if (!touching) break;
                if (!viewport.contains(x, y)) { cancel(); break; }
                if (!dragging && Math.hypot(x - downX, y - downY) > slop) {
                    removeCallbacks(hold);
                    if (armed) { touching = false; break; }
                    dragging = game.beginDrag(viewport.x(downX), viewport.y(downY));
                    if (!dragging) { touching = false; break; }
                }
                if (dragging) game.drag(viewport.x(x), viewport.y(y), false);
                break;
            case MotionEvent.ACTION_UP:
                removeCallbacks(hold);
                if (!touching) break; // A pinch or long press already consumed this gesture.
                if (!viewport.contains(x, y)) { cancel(); break; }
                watchWindow();
                if (dragging) game.drag(viewport.x(x), viewport.y(y), true);
                else if (game.click(viewport.x(downX), viewport.y(downY), armed)) {
                    arm(false);
                    performClick();
                }
                touching = dragging = false;
                break;
        }
        return true;
    }
    @Override public boolean performClick() { super.performClick(); return true; }
}
