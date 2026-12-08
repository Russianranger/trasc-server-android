package io.github.russianranger.trasc;
import java.util.Arrays;
import java.util.Random;

public final class CompanionWindowHostTest {
    static void require(boolean check,String message){if(!check)throw new AssertionError(message);}
    public static void main(String[] args){
        int w=224,h=126;
        int[] before=new int[w*h],after=new int[w*h];
        Arrays.fill(before,0xff2b4736);Arrays.fill(after,0xff2b4736);
        for(int y=2;y<19;y++)for(int x=184;x<213;x++)after[y*w+x]=0xffccc18a;
        for(int i=3;i<8;i++)after[w*85+i]=0xffbbbbbb;
        CompanionWindowFinder.Box q=CompanionWindowFinder.detect(before,after,w,h);
        require(q!=null&&q.x==184&&q.y==2&&q.w==29&&q.h==17,"Edge quantity dialog");
        require(!q.near(null)&&q.near(new CompanionWindowFinder.Box(185,3,30,18)),"Stable region");
        Arrays.fill(after,0xffbbccee);
        require(CompanionWindowFinder.detect(before,after,w,h)==null,"Camera motion");
        after=before.clone();
        for(int i=10;i<160;i++)after[i+20*w]=0xffbbbbbb;
        require(CompanionWindowFinder.detect(before,after,w,h)==null,"Chat line");
        Random random=new Random(5638);
        int[] frame=new int[1280*720],icon=new int[40*40];
        for(int i=0;i<frame.length;i++)frame[i]=0xff000000|random.nextInt(0x1000000);
        for(int i=0;i<icon.length;i++)icon[i]=0xff000000|(i%40/4*24<<16)|(i/160*22<<8)|113;
        for(int y=0;y<40;y++)System.arraycopy(icon,y*40,frame,(653+y)*1280+1193,40);
        CompanionWindowFinder.Box hit=CompanionWindowFinder.locate(frame,1280,720,icon,40);
        require(hit!=null&&Math.abs(hit.x-1193)<=2&&Math.abs(hit.y-653)<=2,"Artwork near edge");
        for(int y=0;y<40;y++)System.arraycopy(icon,y*40,frame,(58+y)*1280+80,40);
        require(CompanionWindowFinder.locate(frame,1280,720,icon,40)==null,"Non-unique item");
        Arrays.fill(icon,0xffb8cbd6);
        require(CompanionWindowFinder.locate(frame,1280,720,icon,40)==null,"No texture");
        System.out.println("PASS: popup framing, movement and cursor rejection, unique artwork and duplicate rejection");
    }
}
