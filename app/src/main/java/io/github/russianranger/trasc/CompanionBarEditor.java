package io.github.russianranger.trasc;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.MotionEvent;
import android.view.View;

/** Calibration uses a frozen local frame. Gestures here never reach the game. */
final class CompanionBarEditor extends View {
    private final Bitmap frame;
    private final CompanionActionLayout layout;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final RectF image = new RectF();
    private final float d;
    private int drag;
    private float startX, startY;
    private int baseX, baseY;
    private float scale;
    private static final int START=1, END=2, MOVE=3;

    CompanionBarEditor(Context c, Bitmap frame, CompanionActionLayout layout){
        super(c);this.frame=frame;this.layout=layout;
        d=c.getResources().getDisplayMetrics().density;
        setContentDescription("Drag either gold corner to frame a row or column of EQ slots. Drag the center to move.");
        setClickable(true);setFocusable(false);
    }

    @Override protected void onSizeChanged(int w,int h,int oldW,int oldH){
        scale=Math.min(w/(float)layout.width,h/(float)layout.height);
        float padX=(w-layout.width*scale)/2f,padY=(h-layout.height*scale)/2f;
        image.set(padX,padY,w-padX,h-padY);
        drag=0;
    }

    private float x(int source){return image.left+source*scale;}
    private float y(int source){return image.top+source*scale;}
    private void handle(Canvas c,float x,float y) {
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0xdd111923); c.drawCircle(x,y,d*6,paint);
        paint.setColor(0xffffd785); c.drawCircle(x,y,d*4,paint);
    }

    @Override protected void onDraw(Canvas c) {
        c.drawColor(0xff070e12);
        paint.setColor(Color.WHITE);
        c.drawBitmap(frame,null,image,paint);
        float l=x(layout.left),t=y(layout.top),r=x(layout.right),b=y(layout.bottom);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0x72000000);
        c.drawRect(image.left,image.top,image.right,t,paint);
        c.drawRect(image.left,b,image.right,image.bottom,paint);
        c.drawRect(image.left,t,l,b,paint);c.drawRect(r,t,image.right,b,paint);
        paint.setColor(0xff64efd7);
        paint.setStrokeWidth(Math.max(1f,d*.8f));paint.setStyle(Paint.Style.STROKE);
        for(int i=1;i<layout.columns;i++) c.drawLine(x(layout.x(i)),t,x(layout.x(i)),b,paint);
        for(int i=1;i<layout.rows();i++) c.drawLine(l,y(layout.y(i)),r,y(layout.y(i)),paint);
        paint.setColor(0xffffd785);paint.setStrokeWidth(d*1.6f);
        c.drawRect(l,t,r,b,paint);
        handle(c,l,t);handle(c,r,b);
        if(drag!=0) {
            float cx=drag==START?l:drag==END?r:(l+r)*.5f;
            float cy=drag==START?t:drag==END?b:(t+b)*.5f;
            magnifier(c,cx,cy);
        }
    }
    private void magnifier(Canvas c,float cx,float cy){
        float radius=Math.min(d*38,Math.min(getWidth(),getHeight())*.28f);
        float x=cx<getWidth()*.5f?getWidth()-radius-d*4:radius+d*4, y=radius+d*4;
        c.save();c.clipRect(x-radius,y-radius,x+radius,y+radius);
        c.drawColor(0xff141b22);paint.setColor(Color.WHITE);
        c.save();c.translate(x,y);c.scale(3,3);c.translate(-cx,-cy);
        c.drawBitmap(frame,null,image,paint);c.restore();
        paint.setStrokeWidth(d);paint.setStyle(Paint.Style.STROKE);
        paint.setColor(0xff64efd7);c.drawLine(x-radius,y,x+radius,y,paint);c.drawLine(x,y-radius,x,y+radius,paint);
        paint.setColor(0xffffd785);paint.setStrokeWidth(d*3);c.drawRect(x-radius,y-radius,x+radius,y+radius,paint);
        c.restore();
    }
    @Override public boolean onTouchEvent(MotionEvent event){
        float px=event.getX(),py=event.getY();
        if(scale<=0)return true;
        switch(event.getActionMasked()){
            case MotionEvent.ACTION_DOWN:
                float l=x(layout.left),t=y(layout.top),r=x(layout.right),b=y(layout.bottom);
                double near=Math.hypot(px-l,py-t),far=Math.hypot(px-r,py-b);
                startX=px;startY=py;
                if(Math.min(near,far)<=d*18)drag=near<=far?START:END;
                else {
                    drag=MOVE;
                    if(px<l-d*6||px>r+d*6||py<t-d*6||py>b+d*6)
                        layout.move(Math.round((px-(l+r)*.5f)/scale),Math.round((py-(t+b)*.5f)/scale));
                }
                baseX=drag==END?layout.right:layout.left;
                baseY=drag==END?layout.bottom:layout.top;
                break;
            case MotionEvent.ACTION_MOVE:
            case MotionEvent.ACTION_UP:
                if(drag==0)break;
                int tx=baseX+Math.round((px-startX)/scale),ty=baseY+Math.round((py-startY)/scale);
                if(drag==MOVE)layout.move(tx-layout.left,ty-layout.top);
                else layout.corner(drag==START,drag==START,tx,ty);
                if(event.getActionMasked()==MotionEvent.ACTION_UP){drag=0;performClick();}
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
            case MotionEvent.ACTION_CANCEL:drag=0;break;
        }
        invalidate();return true;
    }
    @Override public boolean performClick(){super.performClick();return true;}
}
