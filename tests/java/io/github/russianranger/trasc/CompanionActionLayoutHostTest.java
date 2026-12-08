package io.github.russianranger.trasc;

final class CompanionActionLayoutHostTest {
    static void require(boolean ok) {
        if(!ok)throw new AssertionError();
    }
    private static void check(CompanionActionLayout l) {
        require(l.valid());
        for(int slot=0;slot<l.count;slot++){
            int x=l.centerX(slot),y=l.centerY(slot),col=slot%l.columns,row=slot/l.columns;
            require(x>=l.x(col)&&x<l.x(col+1)&&y>=l.y(row)&&y<l.y(row+1));
            require(x>=0&&x<l.width&&y>=0&&y<l.height);
        }
    }
    public static void main(String[] args) {
        CompanionActionLayout top=new CompanionActionLayout(1280,720,0),second=new CompanionActionLayout(1280,720,1),
                gems=new CompanionActionLayout(1280,720,2);
        require(top.centerX(0)==29&&top.centerX(11)==480&&top.centerY(0)==429);
        require(second.centerY(0)==485&&gems.centerX(0)==1255&&gems.centerY(11)==422);
        require(gems.centerX(0)==gems.centerX(11)&&top.centerY(0)==top.centerY(11));
        gems.eightGems();require(gems.count==8&&gems.columns==1);
        String original=top.encode();
        for(String invalid:new String[]{null,"","0,0,8,9,0,1","0,0,22,10,1,12","-1,-1,9,9,1,1",
                "0,0,1600,300,12,12","2,2,-2147483648,-2147483648,1,1",
                "0,0,100,100,12,11","1,2,3,4,-1,8","a,b,c,d,e,f","0,0,1280,720,1,15"}){
            require(!top.restore(invalid)&&original.equals(top.encode()));
        }
        for(int[] dimension:new int[][]{{320,200},{640,480},{960,540},{1280,720},{1920,1080}}){
            for(int page=0;page<3;page++){
                CompanionActionLayout l=new CompanionActionLayout(dimension[0],dimension[1],page);
                check(l);
                for(int i=0;i<12;i++){
                    int previous=l.count; l.nextCount();require(l.count!=previous);
                    for(int k=0;k<12;k++){
                        l.nextShape();check(l);
                        l.move(-9000,9000);check(l);
                        l.move(9000,-9000);check(l);
                        l.corner(true,true,9000,9000);check(l);
                        l.corner(false,false,-9000,-9000);check(l);
                        l.corner(true,true,-9000,-9000);check(l);
                        l.corner(false,false,9000,9000);check(l);
                        CompanionActionLayout again=new CompanionActionLayout(l.width,l.height,0);
                        require(again.restore(l.encode())&&again.encode().equals(l.encode()));
                    }
                }
            }
        }
        System.out.println("PASS EQ bar and spell layouts, coordinates, bounds, calibration and restore");
    }
}
