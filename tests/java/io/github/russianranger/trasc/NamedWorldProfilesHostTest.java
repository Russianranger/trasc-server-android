package io.github.russianranger.trasc;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Properties;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;

public final class NamedWorldProfilesHostTest {
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    interface Attempt { void run() throws Exception; }
    private static void rejected(Attempt attempt) throws Exception {
        try { attempt.run(); } catch (IOException expected) { return; }
        throw new AssertionError("Unexpectedly accepted the world profile");
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createTempDirectory("named-worlds-");
        File files = root.resolve("files").toFile();
        try {
            WorldProfiles profiles = new WorldProfiles(files);
            String repo = "https://github.com/Example/realm", ref = "fork/v1";
            check(profiles.ids().equals(Arrays.asList("custom","traditional","takp")), "Built-ins remain available");
            check(profiles.home("custom").equals(files), "Existing custom files stay at their legacy path");
            profiles.beginSwitch("custom");
            try { rejected(() -> profiles.select("world1")); }
            finally { profiles.endSwitch(); }
            rejected(() -> profiles.create("Triptych", "custom", "rof2", "", ""));
            rejected(() -> profiles.create("line\nbreak", "custom", "rof2", "", ""));
            rejected(() -> profiles.create("Mixed templates", "takp", "hailstone", "", ""));
            rejected(() -> profiles.create("Changed TAKP", "takp", "takp", repo, ref));
            rejected(() -> profiles.create("Bad origin", "custom", "tob", "https://github.com.example/a/b", ""));
            rejected(() -> profiles.create("Bad ref", "custom", "tob", repo, "../main"));
            Files.createDirectories(profiles.home("world1").toPath()); // an interrupted restore can leave an empty directory
            String first = profiles.create("My Realm", "custom", "hailstone", repo, ref);
            check(first.equals("world1") && profiles.current().equals("custom"), "Create one world without switching");
            rejected(() -> profiles.create("my realm", "traditional", "rof2", "", ""));
            String second = profiles.create("My Second Realm", "custom", "tob", "", "");
            check(profiles.repo(first).equals(repo) && profiles.ref(first).equals(ref), "Fork and revision persist");
            check(!profiles.home(first).equals(profiles.home(second)), "Worlds with the same template have isolated homes");
            profiles.beginSwitch("custom");
            try { profiles.select(second); }
            finally { profiles.endSwitch(); }
            WorldProfiles reopened = new WorldProfiles(files);
            check(reopened.current().equals(second) && reopened.activeFamily().equals("custom")
                && reopened.clientKind(second).equals("tob") && reopened.displayName(first).equals("My Realm"),
                "Restore selected slot, template, client and user-visible name");
            rejected(() -> reopened.enter(first));
            check(reopened.home(first).equals(new File(files, "profiles/world1")), "Stable storage ID independent of name");
            Properties copy = reopened.definitions();
            copy.setProperty(first + ".uuid", copy.getProperty(second + ".uuid"));
            rejected(() -> WorldProfiles.validateDefinitions(copy));
            check(!copy.equals(reopened.definitions()), "Registry snapshots cannot mutate live definitions");

            // Two independent callers can never publish incompatible records for the last slot.
            CountDownLatch start = new CountDownLatch(1);
            AtomicInteger accepted = new AtomicInteger(), unexpected = new AtomicInteger();
            Thread[] creators = new Thread[2];
            for (int i = 0; i < creators.length; i++) {
                String name = "Third " + i;
                creators[i] = new Thread(() -> {
                    try {
                        start.await();
                        new WorldProfiles(files).create(name, "takp", "takp", "", "");
                        accepted.incrementAndGet();
                    } catch (IOException full) {
                        if (!full.getMessage().contains("three additional")) unexpected.incrementAndGet();
                    } catch (Exception error) { unexpected.incrementAndGet(); }
                });
                creators[i].start();
            }
            start.countDown();
            for (Thread thread : creators) thread.join();
            check(accepted.get() == 1 && unexpected.get() == 0, "Only one caller gets the last slot");
            reopened.reload();
            check(reopened.ids().size() == 6 && reopened.clientKind("world3").equals("takp"), "Complete six-world catalog");
            rejected(() -> reopened.create("Fourth", "custom", "rof2", "", ""));
            Set<File> temporaryRoots = new HashSet<>();
            for (String id : reopened.ids()) {
                for (boolean server : new boolean[]{true, false}) {
                    ClientTransientPaths paths = new ClientTransientPaths(files, id, server);
                    check(temporaryRoots.add(paths.tmp), "Every server and client has its own short PRoot path");
                    paths.validate();
                }
            }
            Files.delete(files.toPath().resolve(WorldProfiles.REGISTRY_FILE));
            WorldProfiles missing = new WorldProfiles(files);
            rejected(() -> missing.enter("custom"));
            System.out.println("Named world capacity, selection, registry validation, isolation and client templates passed");
        } finally { TarExtractor.remove(root.toFile()); }
    }
}
