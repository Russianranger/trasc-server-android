package io.github.russianranger.trasc;

import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;
import java.security.MessageDigest;
import java.util.*;

/**
 * Stopped, exclusively leased world only. List complete update generations as
 * units. Raw browser paths are never accepted as authority to remove a tree.
 */
final class WorldStorage {
    static final String ROOT="backups/world-update", PREVIOUS=ROOT+"/previous.json";
    static final String RETAIN=ROOT+"/retain-latest";
    private static final String ID="[0-9a-f]{32}", STAGE="world-[0-9a-f]{12}";
    private static final String TRASH=".removing-";
    private static final LinkOption[] NOFOLLOW={LinkOption.NOFOLLOW_LINKS};

    static final class Item {
        final String path,kind;
        final long created;
        final boolean suggested,restore;
        long bytes,files;
        Item(String path,String kind,long created,boolean suggested,boolean restore) {
            this.path=path;this.kind=kind;this.created=created;this.suggested=suggested;this.restore=restore;
        }
    }
    static final class Review {
        final List<Item> items=new ArrayList<>();
        final boolean retain;
        boolean canDiscard;
        int protectedFolders;
        String token;
        Review(boolean retain) {this.retain=retain;}
    }

    private static final class Controls {
        final StorageFiles.Store store;
        final StorageFiles.Policy policy;
        final MessageDigest digest=StorageFiles.digest();
        final Review review;
        final Map<String,Object> previous;
        final String previousId;
        boolean found;
        final String profile;
        Controls(File work,String profile)throws IOException {
            if(!Arrays.asList("custom","traditional","takp").contains(profile))
                throw new IOException("Choose a built-in world to manage its backups");
            this.profile=profile;
            store=new StorageFiles.Store(work);
            policy=new StorageFiles.Policy(store);
            policy.requireReady();
            for(String marker:new String[]{PREVIOUS+".new",ROOT+"/pending.json",ROOT+"/pending.json.new",
                    "backups/gameplay-rules-pending.json","backups/matched-update/pending.json",
                    "backups/custom-deployment/journal.json","backups/custom-deployment/journal.events","run/source-update.json",
                    "run/traditional-stage.json","run/traditional-deploy.json","run/takp-binaries-swap.json",
                    "run/takp-quests-swap.json","run/takp-assets-swap.json","run/takp-maps-swap.json"}) {
                if(store.exists(marker))throw new IOException("Finish pending recovery before cleaning up this world");
            }
            if(store.exists(ROOT))store.requireDirectory(store.resolve(ROOT));
            StorageFiles.hash(digest,"TRASC world storage v1");
            StorageFiles.hash(digest,store.root.toString());
            StorageFiles.hash(digest,profile);
            StorageFiles.hash(digest,policy.signature);
            StorageFiles.hash(digest,String.valueOf(store.identity.fileKey()));
            if(store.exists(RETAIN)&&!store.realFile(RETAIN))throw new IOException("Invalid retention setting");
            review=new Review(store.realFile(RETAIN));
            StorageFiles.hash(digest,Boolean.toString(review.retain));
            previous=store.exists(PREVIOUS)?store.json(PREVIOUS,digest):null;
            previousId=previous==null?"":id(previous);
            // An older save is also the exit route from a restore. Never
            // suggest deleting it, or offer the override for newer progress.
            if(previous!=null&&!Boolean.TRUE.equals(previous.get("preserve_progress"))&&store.realFile(ROOT+"/last-verified.json")&&store.realFile(ROOT+"/report.json")) {
                Map<String,Object> last=store.json(ROOT+"/last-verified.json",digest);
                Map<String,Object> report=store.json(ROOT+"/report.json",digest);
                review.canDiscard=previousId.equals(last.get("checkpoint"))&&previousId.equals(report.get("checkpoint"))
                    &&"verified".equals(last.get("status"))&&Arrays.asList("verified","current").contains(report.get("status"))
                    &&last.get("active") instanceof String&&last.get("active").equals(report.get("active"))
                    &&store.realFile(ROOT+"/active.json")&&store.realFile("server/bin/world")
                    &&store.realDirectory("database/mysql")&&store.realFile("client/current/eqgame.exe");
            }
            StorageFiles.hash(digest,Boolean.toString(review.canDiscard));
        }
        private String id(Map<String,Object> manifest)throws IOException {
            Object value=manifest.get("id"),stamp=manifest.get("created"),inventory=manifest.get("inventory");
            if(!Long.valueOf(1).equals(manifest.get("format"))||!profile.equals(manifest.get("profile"))||
                    !(value instanceof String)||!((String)value).matches(ID)||!(stamp instanceof Number)
                    ||!Double.isFinite(((Number)stamp).doubleValue())||((Number)stamp).doubleValue()<=0
                    ||!(inventory instanceof Map))throw new IOException("Invalid world recovery record. Cleanup blocked.");
            Map<?,?> inv=(Map<?,?>)inventory;
            if(!(inv.get("bytes") instanceof Long)||(Long)inv.get("bytes")<0
                    ||!(inv.get("entries") instanceof Long)||(Long)inv.get("entries")<1
                    ||!String.valueOf(inv.get("sha256")).matches("[0-9a-f]{64}"))
                throw new IOException("Invalid world backup inventory. Cleanup blocked.");
            return (String)value;
        }
        void collect(String parent)throws IOException {
            if(!store.exists(parent))return;
            Path dir=store.resolve(parent);store.requireDirectory(dir);
            List<String> names=new ArrayList<>();
            try(DirectoryStream<Path> children=Files.newDirectoryStream(dir)) {
                for(Path child:children) {
                    String name=child.getFileName().toString();
                    if(parent.equals(ROOT)&&!name.matches(ID)&&!name.startsWith(TRASH))continue;
                    if(parent.equals("builds")&&!name.matches(STAGE)&&!name.startsWith(TRASH))continue;
                    if(parent.equals("backups")&&!policy.reason(parent+"/"+name).isEmpty())continue;
                    names.add(name);
                    if(names.size()>10000)throw new IOException("Too many backups. Clean up individual database exports first.");
                }
            }
            Collections.sort(names);
            for(String name:names) {
                String path=parent+"/"+name;
                BasicFileAttributes a=store.attributes(store.resolve(path));
                long stamp=a.lastModifiedTime().toMillis();
                if(parent.equals("backups")) {
                    if(a.isRegularFile())add(new Item(path,name.startsWith("database-")?"database":"players",stamp,false,false));
                    continue;
                }
                boolean checkpoint=parent.equals(ROOT);
                if(!a.isDirectory()) {review.protectedFolders++; continue;}
                if(name.startsWith(TRASH)) {
                    if(name.substring(TRASH.length()).matches(checkpoint?ID:STAGE))
                        add(new Item(path,"interrupted",stamp,true,false));
                } else if(checkpoint) {
                    String manifest=path+"/manifest.json";
                    if(!store.realDirectory(path+"/world")||!store.realFile(manifest)) {
                        // A power loss while copying the database can predate
                        // the manifest. Never auto-select an incomplete copy.
                        if(!name.equals(previousId)&&!store.exists(manifest)
                                &&store.realDirectory(path+"/world/database/mysql"))
                            add(new Item(path,"partial",stamp,false,false));
                        else review.protectedFolders++;
                        continue;
                    }
                    Map<String,Object> record=store.json(manifest,digest);
                    if(!id(record).equals(name))throw new IOException("World backup folder and manifest disagree");
                    boolean restore=name.equals(previousId);
                    if(restore) {
                        if(!record.equals(previous))throw new IOException("Restore point changed. Cleanup blocked.");
                        found=true;
                    }
                    stamp=(long)(((Number)record.get("created")).doubleValue()*1000);
                    boolean progress=Boolean.TRUE.equals(record.get("preserve_progress"));
                    add(new Item(path,restore?"restore":progress?"progress":"checkpoint",stamp,!restore&&!progress,restore));
                } else {
                    String marker=path+"/sources/current/trasc-source.json";
                    if(!store.realFile(marker)) {review.protectedFolders++;continue;}
                    Object commit=store.json(marker,digest).get("commit");
                    if(!(commit instanceof String)||!((String)commit).matches("[0-9a-f]{40}")
                            ||!name.equals("world-"+((String)commit).substring(0,12))) {
                        review.protectedFolders++;continue;
                    }
                    add(new Item(path,"build",stamp,true,false));
                }
            }
        }

        void add(Item item)throws IOException {
            StorageFiles.hash(digest,item.path);
            StorageFiles.hash(digest,item.kind);
            // Do not build a Node per file. A real checkpoint can contain
            // hundreds of thousands of entries, including a derived maps link.
            Path top=store.resolve(item.path);
            Files.walkFileTree(top,new SimpleFileVisitor<Path>() {
                @Override public FileVisitResult preVisitDirectory(Path p,BasicFileAttributes a) {
                    StorageFiles.metadata(digest,p.toString(),a);
                    return FileVisitResult.CONTINUE;
                }
                @Override public FileVisitResult visitFile(Path p,BasicFileAttributes a)throws IOException {
                    if(!a.isRegularFile()&&!a.isSymbolicLink())throw new IOException("Special file in "+item.path);
                    StorageFiles.metadata(digest,p.toString(),a);
                    if(a.isRegularFile())item.bytes=Math.addExact(item.bytes,a.size());
                    item.files++;
                    return FileVisitResult.CONTINUE;
                }
            });
            review.items.add(item);
        }
    }

    static Review scan(File work)throws IOException {return scan(work,"custom");}
    static Review scan(File work,String profile)throws IOException {
        Controls controls=new Controls(work,profile);
        controls.collect(ROOT);
        if(!controls.previousId.isEmpty()&&!controls.found)throw new IOException("Restore point missing. Cleanup blocked.");
        controls.collect("builds");
        controls.collect("backups");
        controls.store.requireRoot();
        new StorageFiles.Policy(controls.store).requireReady();
        controls.review.token=StorageFiles.hex(controls.digest.digest());
        return controls.review;
    }

    static void retention(File work,boolean enabled)throws IOException {retention(work,"custom",enabled);}
    static void retention(File work,String profile,boolean enabled)throws IOException {
        Controls controls=new Controls(work,profile);
        StorageFiles.Store store=controls.store;
        if(controls.review.retain==enabled)return;
        if(enabled) {
            if(!store.exists("backups"))Files.createDirectory(store.resolve("backups"));
            if(!store.exists(ROOT))Files.createDirectory(store.resolve(ROOT));
            store.requireDirectory(store.resolve(ROOT));
            Files.createFile(store.resolve(RETAIN));
        } else Files.delete(store.resolve(RETAIN));
    }

    static long delete(File work,List<String> paths,String token,String discard)throws IOException {
        return delete(work,"custom",paths,token,discard);
    }
    static long delete(File work,String profile,List<String> paths,String token,String discard)throws IOException {
        if(paths.isEmpty()||paths.size()>500||token==null||!token.matches("[a-f0-9]{64}"))
            throw new IOException("Review the selected backups first");
        Review fresh=scan(work,profile);
        if(!fresh.token.equals(token))throw new IOException("Backups changed. Scan and review them again.");
        Set<String> wanted=new HashSet<>(paths);
        if(wanted.size()!=paths.size())throw new IOException("Duplicate storage selection");
        List<Item> selected=new ArrayList<>();
        for(Item item:fresh.items)if(wanted.remove(item.path)) {
            if(item.restore&&(!fresh.canDiscard||paths.size()!=1||!item.path.equals(discard)))
                throw new IOException("The current restore point is protected");
            selected.add(item);
        }
        if(!wanted.isEmpty())throw new IOException("Only reviewed backup and cache entries may be removed");
        Controls guard=new Controls(work,profile);
        long removed=0;
        for(Item item:selected) {
            StorageFiles.Store store=guard.store;
            store.requireRoot();
            if(store.exists(ROOT+"/pending.json")||store.exists(ROOT+"/pending.json.new"))
                throw new IOException("World recovery is pending");
            Path path=store.resolve(item.path);
            if(item.kind.equals("database")||item.kind.equals("players")) {
                if(!store.realFile(item.path)||!guard.policy.reason(item.path).isEmpty())throw new IOException("Backup changed");
                Files.delete(path);
            } else {
                store.requireDirectory(path);
                Path detached=path.resolveSibling(TRASH+path.getFileName());
                if(!item.kind.equals("interrupted")&&Files.exists(detached,NOFOLLOW))
                    throw new IOException("Finish interrupted cleanup first");
                if(item.restore) {
                    if(!guard.review.canDiscard||!item.path.equals(ROOT+"/"+guard.previousId))
                        throw new IOException("Restore point changed");
                    // A crash can leave an unreferenced copy, never a pointer to half a tree.
                    Files.delete(store.resolve(PREVIOUS));
                } else if(item.path.equals(ROOT+"/"+guard.previousId))
                    throw new IOException("Restore point changed");
                if(!item.kind.equals("interrupted")) {
                    path=Files.move(path,detached,StandardCopyOption.ATOMIC_MOVE);
                }
                removeDetached(path);
            }
            removed+=item.bytes;
        }
        return removed;
    }
    private static void removeDetached(Path tree)throws IOException {
        Files.walkFileTree(tree,new SimpleFileVisitor<Path>() {
            @Override public FileVisitResult visitFile(Path file,BasicFileAttributes attrs)throws IOException {
                Files.delete(file); // no FOLLOW_LINKS, including server/maps
                return FileVisitResult.CONTINUE;
            }
            @Override public FileVisitResult postVisitDirectory(Path dir,IOException error)throws IOException {
                if(error!=null)throw error;
                Files.delete(dir);return FileVisitResult.CONTINUE;
            }
        });
    }
}
