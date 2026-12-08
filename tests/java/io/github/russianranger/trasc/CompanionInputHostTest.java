package io.github.russianranger.trasc;

import java.util.*;

/** Real shared key/button counts and delayed callback ordering with an in-memory sink. */
public final class CompanionInputHostTest {
    static void require(boolean yes) { if (!yes) throw new AssertionError(); }
    static void near(float a, float b) { require(Math.abs(a - b) < .001f); }
    static final class Game extends CompanionControl {
        boolean live = true;
        final ArrayDeque<Runnable> events = new ArrayDeque<>();
        Game(DisplayInput input) { super(input); }
        @Override boolean ready() { return live; }
        @Override void after(int ms, Runnable step) { require(ms >= 50); events.add(step); }
        void flush() { while (!events.isEmpty()) events.remove().run(); }
    }
    public static void main(String[] args) {
        CompanionViewport view = new CompanionViewport();
        view.size(960, 720, 1280, 720);
        near(view.left(), 0);
        near(view.top(), 90);
        require(!view.contains(120, 89) && !view.contains(120, 630));
        require(view.x(480) == 640 && view.y(360) == 360);
        require(view.x(959.99f) == 1279 && view.y(629.99f) == 719);
        view.transform(240, 225, 240, 225, 2);
        require(view.x(240) == 320 && view.y(225) == 180);
        view.transform(240, 225, 300, 255, 1);
        require(view.x(300) == 320 && view.y(255) == 180);
        view.transform(240, 225, -9000, -9000, 999);
        near(view.right(), 960); near(view.bottom(), 720); near(view.zoom(), 8);
        view.restore(Float.NaN, Float.NaN, Float.NaN);
        near(view.zoom(), 1); near(view.centerX(), .5f);
        view.size(500, 550, 1280, 720);
        view.fit(90, 40, 448, 520);
        require(view.x(250) == 314 && view.y(275) == 300);
        require(view.x(0) <= 100 && view.x(499) >= 527 && view.y(0) <= 50 && view.y(549) >= 549);
        float zoom = view.zoom(), x = view.centerX(), y = view.centerY();
        view.size(1000, 1100, 1280, 720);
        near(view.zoom(), zoom); near(view.centerX(), x); near(view.centerY(), y);
        view.restore(1, .1f, .1f);
        near(view.centerX(), .5f); near(view.centerY(), .5f);
        view.size(800, 300, 800, 600);
        require(!view.contains(10, 140) && view.x(200) == 0 && view.y(150) == 300);

        ArrayList<String> log = new ArrayList<>();
        boolean[] relative = {false};
        DisplayInput input = new DisplayInput(new DisplayInput.Sink() {
            public boolean buttons(int mask) { return relative[0]; }
            public void key(int symbol, boolean down) { log.add((char)symbol + (down ? "+" : "-")); }
            public void pointer(int x, int y, int mask) { log.add(x + "," + y + "/" + mask); }
        }, "takp");
        input.size(1280, 720);
        Game game = new Game(input);
        for (String action : new String[]{"KeyI","KeyM","Digit1","Digit0","Minus","Equal"}) {
            require(game.tap(action));
            require(!game.tap(action));
            game.flush();
        }
        require(log.equals(List.of("i+","i-","m+","m-","1+","1-","0+","0-","-+","--","=+","=-")));
        log.clear();
        require(!game.tap("Unknown"));
        input.key("physical", '1', true);
        game.tap("Digit1");
        game.cancel();
        game.flush();
        require(log.equals(List.of("1+")));
        input.key("physical", '1', false);
        require(log.equals(List.of("1+","1-")));
        log.clear();
        require(game.click(16, 8, true));
        game.flush();
        require(log.equals(List.of("16,8/0","16,8/4","16,8/0")));
        log.clear();
        game.beginDrag(14, 10);
        game.drag(1210, 650, true);
        require(log.equals(List.of("14,10/0","14,10/1")));
        game.flush();
        require(log.equals(List.of("14,10/0","14,10/1","1210,650/1","1210,650/0")));
        log.clear();
        game.click(25, 70, true);
        game.click(33, 74, false);
        game.events.remove().run();
        require(log.get(log.size() - 1).equals("33,74/1"));
        game.flush();
        require(log.get(log.size() - 1).equals("33,74/0"));
        log.clear();
        game.beginDrag(7, 8);
        game.drag(900, 410, true);
        game.cancel();
        game.flush();
        require(log.equals(List.of("7,8/0","7,8/1","7,8/0")));
        log.clear();
        input.mouse("touch", 1, true);
        require(!game.canPoint() && !game.click(45, 66, true));
        require(log.equals(List.of("7,8/1")));
        input.mouse("touch", 1, false);
        game.beginDrag(45, 66);
        input.action("MouseRight", true);
        game.drag(60, 90, true);
        game.flush();
        require(log.get(log.size() - 1).equals("45,66/4")); // primary input remains held
        input.action("MouseRight", false);
        require(game.canPoint());
        relative[0] = true;
        input.setMouseLook(true);
        require(!game.click(1, 2, false));
        input.setMouseLook(false);
        game.live = false;
        require(!game.tap("KeyI") && !game.beginDrag(0, 0));
        System.out.println("PASS companion crops, touch, click, drag, hotkeys, cancellation and input ownership");
    }
}
