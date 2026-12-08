package io.github.russianranger.trasc;

import java.io.IOException;

/** Bounded decoder for EQ's square TGA and DDS atlases. Only the addressed tile is allocated. */
final class CompanionTexture {
    private static final int DDS=0x20534444, DXT1=0x31545844, DXT3=0x33545844, DXT5=0x35545844;
    private CompanionTexture(){}

    private static void valid(boolean ok)throws IOException{
        if(!ok)throw new IOException("Unsupported or incomplete texture");
    }
    private static int u16(byte[] b,int i){return (b[i]&255)|((b[i+1]&255)<<8);}
    private static int i32(byte[] b,int i){return u16(b,i)|(u16(b,i+2)<<16);}
    static int side(byte[] b)throws IOException{
        valid(b!=null&&b.length>=18);
        int w,h;
        if(i32(b,0)==DDS){
            valid(b.length>=128&&i32(b,4)==124&&i32(b,76)==32);
            w=i32(b,16);h=i32(b,12);
        }else{
            w=u16(b,12);h=u16(b,14);
        }
        valid(w==h&&(w==256||w==512));
        return w;
    }
    static CompanionAtlas.Tile crop(byte[] b,int x,int y,int width,int height)throws IOException{
        int s=side(b);
        valid(x>=0&&y>=0&&width>0&&height>0&&width<=128&&height<=128&&x<=s-width&&y<=s-height);
        CompanionAtlas.Tile tile=new CompanionAtlas.Tile(width,height);
        if(i32(b,0)==DDS)dds(b,x,y,s,tile);else tga(b,x,y,s,tile);
        return tile;
    }
    private static int bgr(byte[] data,int p,int step){
        return (step==4?data[p+3]<<24:0xff000000)|((data[p+2]&255)<<16)|u16(data,p);
    }
    private static void tga(byte[] b,int x,int y,int s,CompanionAtlas.Tile t)throws IOException{
        int type=b[2]&255,step=(b[16]&255)/8,flags=b[17]&255,start=18+(b[0]&255);
        valid(b[1]==0&&(type==2||type==10)&&(b[16]==24||b[16]==32)&&(flags&0xc0)==0);
        boolean horizontal=(flags&16)!=0,top=(flags&32)!=0;
        if(type==2){
            valid(b.length>=start+s*s*step);
            for(int j=0;j<t.height;j++){
                int row=(top?y+j:s-1-y-j)*s;
                for(int i=0;i<t.width;i++){
                    int col=horizontal?s-1-x-i:x+i;
                    t.pixels[j*t.width+i]=bgr(b,start+(row+col)*step,step);
                }
            }
            return;
        }
        int p=start;
        for(int pos=0;pos<s*s;){
            valid(p<b.length);
            int control=b[p++]&255,count=(control&127)+1;
            boolean repeat=(control&128)!=0;
            int size=step*(repeat?1:count);
            valid(pos+count<=s*s && p+size<=b.length);
            for(int n=0;n<count;n++){
                int px=(pos+n)%s,py=(pos+n)/s;
                int i=(horizontal?s-1-px:px)-x,j=(top?py:s-1-py)-y;
                if(i>=0&&j>=0&&i<t.width&&j<t.height)
                    t.pixels[j*t.width+i]=bgr(b,p+(repeat?0:n)*step,step);
            }
            p+=size;pos+=count;
        }
    }
    private static int component(int n,int mask){
        if(mask==0)return 255;
        int shift=Integer.numberOfTrailingZeros(mask);
        int m=mask>>>shift;
        return (int)((long)((n&mask)>>>shift)*255/m);
    }
    private static int rgb565(int n){
        int r=(n>>>11)&31,g=(n>>>5)&63,b=n&31;
        return ((r<<3|r>>>2)<<16)|((g<<2|g>>>4)<<8)|(b<<3|b>>>2);
    }
    private static int mix(int a,int b,int num,int d){
        int rgb=0;
        for(int shift=0;shift<=16;shift+=8){
            int v=(((a>>>shift)&255)*(d-num)+((b>>>shift)&255)*num)/d;
            rgb|=v<<shift;
        }
        return rgb;
    }
    private static void dds(byte[] b,int x,int y,int side,CompanionAtlas.Tile t)throws IOException{
        int flags=i32(b,80),fmt=i32(b,84);
        if((flags&4)==0){
            int bits=i32(b,88);
            valid((flags&64)!=0&&(bits==16||bits==24||bits==32));
            int bytes=bits/8,r=i32(b,92),g=i32(b,96),blue=i32(b,100),a=i32(b,104);
            int pitch=(i32(b,8)&8)!=0?i32(b,20):side*bytes;
            valid(r!=0&&g!=0&&blue!=0&&pitch>=side*bytes&&pitch<=(b.length-128)/side);
            for(int j=0;j<t.height;j++)for(int i=0;i<t.width;i++){
                int p=128+(y+j)*pitch+(x+i)*bytes;
                int n=bytes==4?i32(b,p):u16(b,p)|(bytes==3?((b[p+2]&255)<<16):0);
                t.pixels[j*t.width+i]=component(n,a)<<24|component(n,r)<<16|component(n,g)<<8|component(n,blue);
            }
            return;
        }
        valid(fmt==DXT1||fmt==DXT3||fmt==DXT5);
        int stride=fmt==DXT1?8:16;
        valid(b.length>=128+(side/4)*(side/4)*stride);
        int[] colors=new int[4],alpha=new int[8];
        for(int by=y/4;by<=(y+t.height-1)/4;by++)for(int bx=x/4;bx<=(x+t.width-1)/4;bx++){
            int p=128+(by*(side/4)+bx)*stride,cp=p+stride-8;
            int c0=u16(b,cp),c1=u16(b,cp+2),codes=i32(b,cp+4);
            colors[0]=rgb565(c0);
            colors[1]=rgb565(c1);
            boolean transparent=fmt==DXT1&&c0<=c1;
            colors[2]=mix(colors[0],colors[1],1,transparent?2:3);
            colors[3]=transparent?0:mix(colors[0],colors[1],2,3);
            long lookup=0;
            if(fmt==DXT5){
                alpha[0]=b[p]&255;alpha[1]=b[p+1]&255;
                int denominator=alpha[0]>alpha[1]?7:5;
                alpha[6]=0;alpha[7]=255;
                for(int k=1;k<denominator;k++)
                    alpha[k+1]=((denominator-k)*alpha[0]+k*alpha[1])/denominator;
                for(int k=0;k<6;k++)lookup|=(b[p+2+k]&255L)<<(8*k);
            }
            for(int k=0;k<16;k++){
                int i=bx*4+k%4-x,j=by*4+k/4-y;
                if(i<0||j<0||i>=t.width||j>=t.height)continue;
                int code=(codes>>>(k*2))&3,a=255;
                if(transparent&&code==3)a=0;
                if(fmt==DXT3)a=((b[p+k/2]>>>(k%2*4))&15)*17;
                if(fmt==DXT5)a=alpha[(int)((lookup>>>(3*k))&7)];
                t.pixels[j*t.width+i]=a<<24|colors[code];
            }
        }
    }
}
