package io.github.russianranger.trasc;

public final class CompanionMapProjectionHostTest {
    private static void require(boolean condition, String what) {
        if (!condition) throw new AssertionError(what);
    }

    private static void near(float actual, float expected, String what) {
        require(Math.abs(actual - expected) < .01f, what + " was " + actual + ", expected " + expected);
    }

    public static void main(String[] args) {
        CompanionMapProjection p = new CompanionMapProjection();
        p.resize(500, 300, 25);
        p.add(-100, -50);
        p.add(100, 50);
        p.fit();
        near(p.x(-100), 25, "left margin");
        near(p.x(100), 475, "right margin");
        near(p.y(0), 150, "vertical center");
        p.position(50, 20);
        near(p.markerX(), p.x(-50), "inverted world X");
        near(p.markerY(), p.y(-20), "inverted world Y");
        near(CompanionMapProjection.rotation(0), 0, "north");
        near(CompanionMapProjection.rotation(128), -90, "west");
        near(CompanionMapProjection.rotation(256), -180, "south");
        near(CompanionMapProjection.rotation(384), -270, "east");
        near(CompanionMapProjection.rotation(512), 0, "heading wrap");
        float focusX = p.x(-20), focusY = p.y(10);
        p.zoom(2, focusX, focusY, true);
        near(p.x(-20), focusX, "pinch focus X");
        near(p.y(10), focusY, "pinch focus Y");
        p.pan(12, -25);
        near(p.x(-20), focusX + 12, "drag X");
        near(p.y(10), focusY - 25, "drag Y");
        p.position(20, -15);
        near(p.x(-20), focusX + 12, "refresh preserves manual pan");
        p.recenter();
        near(p.markerX(), 250, "recenter X");
        near(p.markerY(), 150, "recenter Y");
        p.position(-20, 5);
        near(p.markerX(), 250, "follow next sample");
        p.resize(300, 450, 25);
        near(p.markerX(), 150, "follow after resize");
        near(p.markerY(), 225, "follow Y after resize");
        p.fit();
        p.position(200, -180);
        require(p.markerX() >= 24.99f && p.markerY() <= 425.01f, "fit includes outlying player");
        float initial = p.scale();
        p.zoom(1000, 0, 0, false);
        near(p.scale(), initial * 128, "zoom ceiling");
        p.zoom(.00001f, 0, 0, false);
        near(p.scale(), initial, "zoom floor");
        p.zoom(Float.NaN, 0, 0, false);
        p.pan(Float.POSITIVE_INFINITY, 0);
        near(p.scale(), initial, "invalid gestures ignored");
        p.position(Float.NaN, 5);
        require(!p.hasPlayer() && p.hasChart(), "missing position must not invent a player");
        p.clear();
        p.add(Float.NaN, 0);
        p.add(-Float.MAX_VALUE, 0);
        require(!p.hasChart(), "ignore malformed map lines");
        p.add(500, 500);
        p.resize(1, 1, 10);
        require(Float.isFinite(p.scale()) && p.scale() > 0, "single map point on tiny screen");
        near(p.x(500), .5f, "single point center");
        System.out.println("PASS: EQ map coordinates, heading, pinch anchor, pan, follow, fit, resize and invalid data");
    }
}
