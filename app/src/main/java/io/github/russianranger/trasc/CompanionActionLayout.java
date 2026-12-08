package io.github.russianranger.trasc;

/** Source rectangles in unscaled client pixels. Draw and tap use the same cells. */
final class CompanionActionLayout {
    final int width, height;
    int left, top, right, bottom, columns, count;

    CompanionActionLayout(int width, int height, int bar) {
        this.width = width;
        this.height = height;
        // RoF2, two horizontal bars above chat and the gem strip along the right edge.
        // A preview is required before these suggested coordinates send any input.
        boolean spells = bar == 2;
        count = 12;
        columns = spells ? 1 : count;
        int y = bar == 0 ? 410 : 466;
        left = Math.round(width * (spells ? 1236 : 9) / 1280f);
        right = Math.round(width * (spells ? 1274 : 501) / 1280f);
        top = Math.round(height * (spells ? 20 : y) / 720f);
        bottom = Math.round(height * (spells ? 440 : y + 39) / 720f);
    }

    void eightGems(){
        if(columns==1&&count==12)reshape(8,1);
    }

    int rows() { return count / columns; }
    int x(int column) { return left + Math.round((right-left)*column/(float)columns); }
    int y(int row) { return top + Math.round((bottom-top)*row/(float)rows()); }
    int centerX(int slot) { return (x(slot%columns) + x(slot%columns+1))/2; }
    int centerY(int slot) { return (y(slot/columns) + y(slot/columns+1))/2; }
    boolean valid() {
        return count>0 && count<=12 && columns>0 && count%columns==0 &&
                left>=0 && top>=0 && right>left && bottom>top && right<=width && bottom<=height &&
                right-left>=6*columns && bottom-top>=6*rows();
    }
    String encode() {
        return left+","+top+","+right+","+bottom+","+columns+","+count;
    }
    boolean restore(String text) {
        if(text==null || text.length()>64) return false;
        String[] f=text.split(",",-1);
        if(f.length!=6)return false;
        CompanionActionLayout candidate = new CompanionActionLayout(width,height,0);
        try {
            candidate.left=Integer.parseInt(f[0]);
            candidate.top=Integer.parseInt(f[1]);
            candidate.right=Integer.parseInt(f[2]);
            candidate.bottom=Integer.parseInt(f[3]);
            candidate.columns=Integer.parseInt(f[4]);
            candidate.count=Integer.parseInt(f[5]);
        } catch(NumberFormatException e) {return false;}
        if(!candidate.valid())return false;
        left=candidate.left; top=candidate.top; right=candidate.right; bottom=candidate.bottom;
        columns=candidate.columns; count=candidate.count;
        return true;
    }

    private static int limit(int n,int min,int max){return Math.min(max,Math.max(min,n));}
    void move(int dx,int dy){
        dx=limit(dx,-left,width-right); dy=limit(dy,-top,height-bottom);
        left+=dx;right+=dx;top+=dy;bottom+=dy;
    }
    void corner(boolean west,boolean north,int x,int y){
        if(west)left=limit(x,0,right-columns*6);
        else right=limit(x,left+columns*6,width);
        if(north)top=limit(y,0,bottom-rows()*6);
        else bottom=limit(y,top+rows()*6,height);
    }
    /** Keep a visible, roughly square cell size as the arrangement changes. */
    private void reshape(int nextCount,int nextColumns) {
        int cx=(left+right)/2,cy=(top+bottom)/2;
        int cellW=(right-left)/columns,cellH=(bottom-top)/rows();
        count=nextCount;columns=nextColumns;
        int w=Math.min(width,Math.max(6,cellW)*columns);
        int h=Math.min(height,Math.max(6,cellH)*rows());
        left=limit(cx-w/2,0,width-w);right=left+w;
        top=limit(cy-h/2,0,height-h);bottom=top+h;
    }
    void nextShape(){
        int c=columns;
        do {c=c==1?count:c-1;}while(count%c!=0);
        reshape(count,c);
    }
    void nextCount(){
        int n=count==1?12:count-1;
        reshape(n,columns==1?1:n);
    }
}
