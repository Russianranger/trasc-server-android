package io.github.russianranger.trasc;


/**
 * Visual hints only. New, window-shaped regions after an explicit click can
 * change the magnification. They never identify an item or submit input.
 */
final class CompanionWindowFinder {
    static final class Box {
        final int x,y,w,h;
        Box(int x,int y,int w,int h){this.x=x;this.y=y;this.w=w;this.h=h;}
        boolean near(Box b){
            return b!=null && Math.abs(x-b.x)<=3 && Math.abs(y-b.y)<=3 &&
                   Math.abs(w-b.w)<=4 && Math.abs(h-b.h)<=4;
        }
    }
    static int distance(int a,int b){
        return Math.abs((a>>16&255)-(b>>16&255))+
                Math.abs((a>>8&255)-(b>>8&255))+Math.abs((a&255)-(b&255));
    }
    static Box detect(int[] before,int[] after,int width,int height){
        if(width<20||height<16||width>320||height>240||before==null||after==null||
           before.length!=width*height||after.length!=width*height)return null;
        int n=width*height;
        byte[] changed=new byte[n];
        int count=0;
        for(int i=0;i<n;i++)if(distance(before[i],after[i])>67){changed[i]=1;count++;}
        // Refuse cuts, major camera motion and tiny cursor-only changes.
        if(count>n*.54f||count<32)return null;
        int[] queue=new int[n];
        Box best=null;
        int highest=0;
        for(int i=0;i<n;i++){
            if(changed[i]!=1)continue;
            int start=0,tail=1;
            changed[i]=2;queue[0]=i;
            int l=width,t=height,r=0,b=0;
            while(start<tail){
                int p=queue[start++],x=p%width,y=p/width;
                l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
                for(int a=Math.max(0,y-1);a<=Math.min(height-1,y+1);a++)
                    for(int u=Math.max(0,x-1);u<=Math.min(width-1,x+1);u++){
                        int q=a*width+u;
                        if(changed[q]==1){changed[q]=2;queue[tail++]=q;}
                    }
            }
            int w=r-l+1,h=b-t+1,area=w*h;
            if(w<10||h<7||w<width/17||h<height/18||area>n*.51f||
               tail<area*.55f||w>h*4||h>w*4)continue;
            // A dialog has at least three relatively straight sides.
            int borders=0;
            for(int side=0;side<4;side++){
                int edge=0,length=side<2?w:h;
                for(int k=0;k<length;k++){
                    int a=side<2?l+k:side==2?l:r;
                    int y=side<2?(side==0?t:b):t+k;
                    int step=side<2?(side==0?width:-width):(side==2?1:-1);
                    int p=y*width+a;
                    if(changed[p]>0||changed[p+step]>0)edge++;
                }
                if(edge*4>=length*3)borders++;
            }
            if(borders<3)continue;
            if(tail>highest){highest=tail;best=new Box(l,t,w,h);}
        }
        return best;
    }

    /** Match only visible artwork. Reject low-detail images and nearly equal second matches. */
    static Box locate(int[] frame,int width,int height,int[] icon,int side) {
        if(width<24||height<24||width>2048||height>1536||frame==null||frame.length!=width*height||
           side<16||side>128||icon==null||icon.length!=side*side)return null;
        int[] xs=new int[100],ys=new int[100],colors=new int[100];
        int samples=0,diversity=0;
        for(int j=0;j<10;j++)for(int i=0;i<10;i++){
            int x=(i*2+1)*side/20,y=(j*2+1)*side/20;
            int c=icon[y*side+x];
            if((c>>>24)<200||Math.max(c>>16&255,Math.max(c>>8&255,c&255))<30)continue;
            xs[samples]=x;ys[samples]=y;colors[samples]=c;
            if(samples>0)diversity+=distance(c,colors[samples-1]);
            samples++;
        }
        if(samples<12||diversity<samples*28)return null;
        // Mix rows so poor matches bail out early without favoring a particular corner.
        for(int i=0;i<samples;i++){
            int j=(i*37+11)%samples;
            int k=xs[i];xs[i]=xs[j];xs[j]=k;
            k=ys[i];ys[i]=ys[j];ys[j]=k;k=colors[i];colors[i]=colors[j];colors[j]=k;
        }
        int best=103,second=Integer.MAX_VALUE;
        Box hit=null;
        int[] offsets=new int[samples];
        for(int size:new int[]{40,36,32,28,24,44,48,52,60,64}){
            if(size>width||size>height)continue;
            for(int i=0;i<samples;i++)
                offsets[i]=Math.min(size-1,(ys[i]*size+side/2)/side)*width+Math.min(size-1,(xs[i]*size+side/2)/side);
            for(int y=0;y<=height-size;y+=2){
                if(Thread.currentThread().isInterrupted())return null;
                for(int x=0;x<=width-size;x+=2){
                    int score=score(frame,y*width+x,offsets,colors,samples,Math.min(124,best+22));
                    if(score>best+20)continue;
                    int bx=x,by=y;
                    if(score>0)for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
                        if(x+dx<0||y+dy<0||x+dx+size>width||y+dy+size>height)continue;
                        int test=score(frame,(y+dy)*width+x+dx,offsets,colors,samples,score);
                        if(test<score){score=test;bx=x+dx;by=y+dy;}
                    }
                    boolean same=hit!=null && Math.abs(bx-hit.x)<size*.6 && Math.abs(by-hit.y)<size*.6;
                    if(score<best){
                        if(!same&&hit!=null)second=best;
                        best=score;hit=new Box(bx,by,size,size);
                    }else if(!same)second=Math.min(second,score);
                }
            }
        }
        return best<=86&&second>best+12?hit:null;
    }
    private static int score(int[] frame,int origin,int[] offsets,int[] colors,int count,int cutoff){
        int sum=0;
        for(int i=0;i<count;i++){
            sum+=distance(frame[origin+offsets[i]],colors[i]);
            if((i==4||i==11||i==23)&&sum>(i+1)*(cutoff+32))return 999;
            if(sum>cutoff*count)return 999;
        }
        return sum/count;
    }
    private CompanionWindowFinder(){}
}
