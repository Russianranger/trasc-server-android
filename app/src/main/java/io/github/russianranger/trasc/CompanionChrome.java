package io.github.russianranger.trasc;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.widget.TextView;

import java.util.Random;

/** A small repeating mineral texture, cut metal trims and recessed action keys.
 *  The classic palette follows the blue slate and parchment of the RoF2 skin. */
final class CompanionChrome {
    private static Bitmap slate;
    final boolean dark;
    final int ink, accent, muted;
    final float density;
    private final Context context;

    CompanionChrome(Context c,boolean dark) {
        this.dark=dark; context=c;
        density=c.getResources().getDisplayMetrics().density;
        ink=dark?0xfff6eacd:0xfffff6dc;
        accent=dark?0xffedcd83:0xffcaddff;
        muted=dark?0xffc1b597:0xffd0d6ea;
    }
    int dp(float n){return Math.round(n*density);}
    private static int clamp(double c){return Math.min(255,Math.max(0,(int)c));}
    private static synchronized Bitmap stone(){
        if(slate!=null) return slate;
        final int s=192;
        int[] p=new int[s*s];
        Random r=new Random(55724);
        double[] noise=new double[s*s];
        for(int step=48; step>=1; step/=2){
            int n=s/step;
            double[][] v=new double[n][n];
            for(int x=0;x<n;x++)for(int y=0;y<n;y++)v[x][y]=r.nextGaussian();
            for(int y=0;y<s;y++) for(int x=0;x<s;x++){
                double fx=(x%step)/(double)step,fy=(y%step)/(double)step;
                int a=x/step,b=y/step,i=(a+1)%n,j=(b+1)%n;
                noise[y*s+x]+=((v[a][b]*(1-fx)+v[i][b]*fx)*(1-fy)
                         +(v[a][j]*(1-fx)+v[i][j]*fx)*fy)*(step==1?4:8);
            }
        }
        for(int i=0;i<p.length;i++){
            double h=noise[i], vein=7*Math.sin(h*.26+i%192*.065);
            p[i]=Color.rgb(clamp(86+h+vein),clamp(87+h*.94),clamp(109+h*1.12-vein*.45));
        }
        slate=Bitmap.createBitmap(p,s,s,Bitmap.Config.ARGB_8888);return slate;
    }

    TextView label(String text,float size,boolean heading){
        TextView v=new TextView(context);v.setGravity(Gravity.CENTER);v.setText(text);
        v.setTypeface(heading?Typeface.SERIF:Typeface.SANS_SERIF,heading?Typeface.BOLD:Typeface.NORMAL);
        v.setIncludeFontPadding(false);v.setTextColor(heading?ink:muted);
        v.setTextSize(TypedValue.COMPLEX_UNIT_DIP,size);
        v.setShadowLayer(Math.max(1,dp(1)),0,dp(1),0xbb000000);
        return v;
    }
    TextView key(String text,String description,boolean tab){
        TextView v=label(text,tab?15:14,true);
        v.setContentDescription(description);v.setSingleLine(true);
        v.setPadding(dp(4),0,dp(4),0);
        v.setAutoSizeTextTypeUniformWithConfiguration(9,tab?17:16,1,TypedValue.COMPLEX_UNIT_DIP);
        v.setBackground(new Trim(tab?1:2));v.setFocusable(false);
        v.setClickable(true);
        return v;
    }
    Drawable frame(){return new Trim(0);}
    Drawable keyFrame(){return new Trim(3);}
    private final class Trim extends Drawable {
        final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        final Path cut=new Path();
        final int role;
        boolean down,chosen;
        Shader bg;
        Trim(int role){this.role=role;}
        @Override public boolean isStateful(){return role!=0;}
        @Override protected boolean onStateChange(int[] states){
            boolean pressed=false,selected=false;
            for(int state:states){
                pressed|=state==android.R.attr.state_pressed;
                selected|=state==android.R.attr.state_selected;
            }
            if(pressed==down && selected==chosen)return false;
            down=pressed;chosen=selected;bg=null;invalidateSelf();return true;
        }
        @Override protected void onBoundsChange(Rect r){bg=null;}
        private void line(Canvas c,float x,float y,float ex,float ey,int color,float width){
            p.setStrokeWidth(width);p.setColor(color);c.drawLine(x,y,ex,ey,p);
        }
        @Override public void draw(Canvas c){
            Rect b=getBounds();float w=b.width(),h=b.height();
            if(w<2||h<2)return;
            c.save();c.translate(b.left,b.top);
            float unit=Math.max(1,density*.65f),k=Math.min(Math.min(w,h)/6,dp(role==0?2:5));
            boolean active=down||chosen;
            if(bg==null){
                if(!dark&&!active){
                    BitmapShader rock=new BitmapShader(stone(),Shader.TileMode.REPEAT,Shader.TileMode.REPEAT);
                    Matrix m=new Matrix();m.setScale(density*.73f,density*.73f);rock.setLocalMatrix(m);bg=rock;
                }else{
                    int top=dark?(active?0xff236359:role==0?0xff1a2626:0xff273432):0xff6178a6;
                    int bot=dark?(active?0xff0a2828:0xff0e1619):0xff27334f;
                    bg=new LinearGradient(0,0,0,h,down?bot:top,down?top:bot,Shader.TileMode.CLAMP);
                }
            }
            cut.reset();cut.moveTo(k,unit);cut.lineTo(w-k,unit);cut.lineTo(w-unit,k);
            cut.lineTo(w-unit,h-k);cut.lineTo(w-k,h-unit);cut.lineTo(k,h-unit);
            cut.lineTo(unit,h-k);cut.lineTo(unit,k);cut.close();
            p.setStyle(Paint.Style.FILL);p.setColor(dark?0xff070f10:0xff171824);
            c.drawRect(0,0,w,h,p);
            p.setShader(bg);c.drawPath(cut,p);p.setShader(null);
            if(!dark&&!active&&role!=0){p.setColor(role==3?0x74090d18:0x930b1123);c.drawPath(cut,p);}
            p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(active?2*unit:unit);
            p.setColor(active?(dark?0xffebcd82:0xffffedb0):dark?0xff92764b:0xff9298aa);c.drawPath(cut,p);
            line(c,k,unit*2.7f,w-k,unit*2.7f,down?0x88000000:0x55fff1cd,unit);
            line(c,k,h-unit*2.7f,w-k,h-unit*2.7f,0xaa09090c,unit);
            if(role==3||role==0){
                float pad=unit*4,len=Math.min(dp(12),Math.min(h,w)*.16f);
                for(int i=0;i<4;i++){
                    c.save();c.translate((i&1)==0?0:w,(i&2)==0?0:h);
                    c.scale((i&1)==0?1:-1,(i&2)==0?1:-1);
                    int metal=dark?0xffc99f5d:0xffc2b292;
                    line(c,pad,pad,pad+len,pad,metal,unit);
                    line(c,pad,pad,pad,pad+len,metal,unit);
                    p.setStyle(Paint.Style.FILL);p.setColor(metal);
                    c.drawCircle(pad+unit*2.8f,pad+unit*2.8f,unit*1.15f,p);
                    c.restore();
                }
            }
            if(chosen&&role==1){
                float y=h-unit*4.6f;
                line(c,w*.18f,y,w*.82f,y,0xffefcb7a,unit*1.75f);
                c.save();c.rotate(45,w/2,y);p.setColor(0xffffdf98);p.setStyle(Paint.Style.FILL);
                c.drawRect(w/2-unit*2,y-unit*2,w/2+unit*2,y+unit*2,p);c.restore();
            }
            c.restore();
        }
        @Override public void setAlpha(int a){ }
        @Override public void setColorFilter(ColorFilter filter){ }
        @Override public int getOpacity(){return PixelFormat.OPAQUE;}
    }
}
