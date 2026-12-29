package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.security.MessageDigest;
import java.util.*;

/** Caller owns the exclusive maintenance lease and has stopped both runtimes.
 * The browser supplies no path. Custom shares its parent with the registry
 * and the other worlds, so its parent can never be an erase target.
 */
final class ProfileClear {
    private static final LinkOption[] NOFOLLOW={LinkOption.NOFOLLOW_LINKS};
    private final WorldProfiles profiles;
    private final Path stage;
    private final List<Path> roots=new ArrayList<>();
    final String id;
    interface Preferences { void clear(String profile) throws IOException; }
    interface Hook { void moved(int index) throws IOException; }

    ProfileClear(WorldProfiles profiles,File cache,String id)throws IOException {
        this.profiles=profiles;
        this.id=WorldProfiles.valid(id);
        Path home=profiles.home(id).toPath();
        stage=profiles.base.toPath().resolve(".clear-"+id);
        if(Files.isSymbolicLink(profiles.base.toPath())||Files.isSymbolicLink(cache.toPath()))
            throw new IOException("Invalid profile storage");
        // Keep this order stable across versions for interrupted transactions.
        if("custom".equals(id)) {
            for(String name:new String[]{"work","rootfs","backend","rootfs-previous","rootfs-install",
                    "work-session-previous","rootfs-session-previous","session-stage","client-backend","client-runtime-install"})roots.add(home.resolve(name));
        } else roots.add(home);
        roots.add(new ClientTransientPaths(profiles.base,id).tmp.toPath());
        roots.add(new ClientTransientPaths(profiles.base,id,true).tmp.toPath());
        roots.add(cache.toPath().resolve(id+"-client"));
        roots.add(cache.toPath().resolve(id));
    }

    static final class Review {
        final String id;
        final String token=UUID.randomUUID().toString();
        final long started=System.nanoTime();
        final MessageDigest digest=StorageFiles.digest();
        String signature;
        long bytes,files;
        Review(String id){this.id=id;StorageFiles.hash(digest,id);}
        void measure(Path path)throws IOException {
            BasicFileAttributes a=Files.readAttributes(path,BasicFileAttributes.class,NOFOLLOW);
            StorageFiles.metadata(digest,path.toString(),a);
            if(a.isDirectory()){
                List<Path> children=new ArrayList<>();
                try(DirectoryStream<Path> items=Files.newDirectoryStream(path)){
                    for(Path child:items)children.add(child);
                }
                Collections.sort(children);
                for(Path child:children)measure(child);
            } else {
                files++;
                if(a.isRegularFile())bytes=Math.addExact(bytes,a.size());
            }
        }
    }

    private static boolean exists(Path path){return Files.exists(path,NOFOLLOW);}
    private static void sync(Path path)throws IOException {AllProfileSwap.syncDirectory(path.toFile());}
    private static void move(Path from,Path to)throws IOException {
        if(exists(to))throw new IOException("Clear interrupted. Original files retained.");
        Files.move(from,to,StandardCopyOption.ATOMIC_MOVE);
        sync(from.getParent());sync(to.getParent());
    }

    Review review()throws IOException {
        if(!profiles.current().equals(id)||!profiles.ids().contains(id)||AllProfileSwap.pending(profiles.base)
                ||exists(stage))throw new IOException("World changed or recovery is pending. Reopen the launcher.");
        Path home=profiles.home(id).toPath();
        for(String marker:new String[]{"session-swap.properties","work/.sd-links/migrating","work/backups/world-update/pending.json",
                "work/backups/world-update/pending.json.new","work/run/traditional-deploy.json",
                "work/run/traditional-stage.json","work/run/source-update.json","work/run/takp-binaries-swap.json",
                "work/run/takp-assets-swap.json","work/run/takp-maps-swap.json","work/run/takp-quests-swap.json",
                "work/backups/custom-deployment/journal.json","work/backups/custom-deployment/journal.events",
                "work/backups/matched-update/pending.json","work/backups/gameplay-rules-pending.json"}){
            Path current=home;
            for(String part:marker.split("/")){
                current=current.resolve(part);
                if(Files.isSymbolicLink(current))throw new IOException("Invalid linked recovery path");
            }
            if(exists(current))throw new IOException("Finish this world's pending recovery before clearing it");
        }
        Review result=new Review(id);
        StorageFiles.hash(result.digest,profiles.displayName(id));
        for(Path root:roots) {
            if(Files.isSymbolicLink(root))throw new IOException("Linked profile roots cannot be cleared");
            if(exists(root))result.measure(root);
        }
        result.signature=StorageFiles.hex(result.digest.digest());
        return result;
    }

    void clear(Review prior,String token,String typed,Preferences preferences,Hook hook)throws IOException {
        if(prior==null||!prior.id.equals(id)||!prior.token.equals(token)||!"CLEAR".equals(typed)
                ||System.nanoTime()-prior.started>600_000_000_000L||!prior.signature.equals(review().signature))
            throw new IOException("Profile data changed or confirmation expired. Review this world again.");
        Files.createDirectory(stage);
        sync(stage.getParent());
        try {
            for(int i=0;i<roots.size();i++) {
                Path root=roots.get(i);
                if(exists(root)){
                    move(root,stage.resolve(Integer.toString(i)));
                    hook.moved(i);
                }
            }
            // No content is unlinked before this boundary. If the app exits
            // during deletion, recovery will touch only detached trees.
            Files.createFile(stage.resolve("committed"));
            sync(stage);
        } catch(IOException failure) {
            recover(preferences);
            throw failure;
        }
        recover(preferences);
    }

    void recover(Preferences preferences)throws IOException {
        if(!exists(stage))return;
        if(!Files.isDirectory(stage,NOFOLLOW))throw new IOException("Invalid profile clear journal");
        Path marker=stage.resolve("committed");
        boolean committed=Files.isRegularFile(marker,NOFOLLOW);
        if(!committed&&exists(marker))throw new IOException("Invalid profile clear marker");
        if(committed)preferences.clear(id);
        for(int i=roots.size()-1;i>=0;i--){
            Path saved=stage.resolve(Integer.toString(i));
            if(!exists(saved))continue;
            if(committed)SessionArchive.removeTree(saved.toFile());
            else move(saved,roots.get(i));
        }
        sync(stage);
        if(committed)Files.delete(marker);
        Files.delete(stage);
        sync(stage.getParent());
    }

    static void recoverAll(WorldProfiles profiles,File cache,Preferences preferences)throws IOException {
        for(String id:profiles.ids()){
            if(exists(profiles.base.toPath().resolve(".clear-"+id)))
                new ProfileClear(profiles,cache,id).recover(preferences);
        }
    }
}
