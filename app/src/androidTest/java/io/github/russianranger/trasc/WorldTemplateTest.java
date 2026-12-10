package io.github.russianranger.trasc;

import android.content.Context;
import android.net.Uri;

import org.json.JSONObject;
import org.json.JSONArray;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/** Exercise the same stream and JSON APIs as the SAF picker in an isolated profile registry. */
final class WorldTemplateTest {
    private WorldTemplateTest() {}

    private static void reject(byte[] bytes) {
        try {
            WorldTemplate.read(new ByteArrayInputStream(bytes));
        } catch (Exception expected) {
            return;
        }
        throw new AssertionError("Invalid world recipe was accepted");
    }

    static void run(Context context) throws Exception {
        File base = Files.createTempDirectory(context.getCacheDir().toPath(), "template-test-").toFile();
        try {
            WorldProfiles profiles = new WorldProfiles(base);
            JSONObject recipe = new JSONObject().put("version", 1).put("name", "Frost Keep")
                    .put("family", "traditional").put("client", "hailstone")
                    .put("repo", "https://github.com/example/server").put("ref", "main");
            Uri uri = Uri.fromFile(new File(base, "frost-keep.json"));
            try (OutputStream out = context.getContentResolver().openOutputStream(uri, "wt")) {
                WorldTemplate.write(out, recipe);
            }
            JSONObject preview;
            try (InputStream in = context.getContentResolver().openInputStream(uri)) {
                preview = WorldTemplate.read(in);
            }
            if (profiles.ids().size() != 3 || preview.length() != recipe.length())
                throw new AssertionError("Preview must preserve public fields and leave the switcher untouched");
            for (String key : new String[]{"version", "name", "family", "client", "repo", "ref"})
                if (!recipe.get(key).equals(preview.get(key))) throw new AssertionError("Changed recipe field " + key);

            reject(new JSONObject(preview.toString()).put("password", "private").toString().getBytes(StandardCharsets.UTF_8));
            reject(new JSONObject(preview.toString()).put("version", 2).toString().getBytes(StandardCharsets.UTF_8));
            reject(new JSONObject(preview.toString()).put("family", "takp").toString().getBytes(StandardCharsets.UTF_8));
            reject((preview + " {}").getBytes(StandardCharsets.UTF_8));
            reject(new byte[]{(byte)0xff});
            reject(new byte[192 * 1024 + 1]);
            String hash=WorldTemplate.fingerprint(new ByteArrayInputStream("abc".getBytes(StandardCharsets.UTF_8)));
            if (!hash.equals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
                throw new AssertionError("Incorrect SHA-256 fingerprint");

            String id = WorldTemplate.create(profiles, preview);
            profiles.reload();
            if (!"world1".equals(id) || !"Frost Keep".equals(profiles.displayName(id)) ||
                    !"traditional".equals(profiles.family(id)) || !"hailstone".equals(profiles.clientKind(id)) ||
                    !recipe.getString("repo").equals(profiles.repo(id)) || !"main".equals(profiles.ref(id)))
                throw new AssertionError("Confirmed recipe must create the named slot with its client and source");

            JSONObject dependency=new JSONObject().put("id","math").put("kind","dependency").put("label","Math headers")
                    .put("filename","math.zip").put("sha256",hash).put("target","libs/math").put("stripRoot","math-2");
            JSONObject builds=new JSONObject().put("label","Client A").put("sha256",hash);
            JSONObject requirements=new JSONObject().put("files",new JSONArray().put(dependency)).put("client_builds",new JSONArray().put(builds));
            JSONObject extended=new JSONObject(recipe.toString()).put("version",2).put("name","Snowfall").put("requirements",requirements);
            try(OutputStream out=context.getContentResolver().openOutputStream(uri,"wt")){WorldTemplate.write(out,extended);}
            JSONObject loaded;
            try(InputStream in=context.getContentResolver().openInputStream(uri)){loaded=WorldTemplate.read(in);}
            String second=WorldTemplate.create(profiles,loaded);
            profiles.reload();
            JSONObject stored=WorldTemplate.worldRecord(profiles,second);
            JSONObject savedFile=stored.getJSONObject("requirements").getJSONArray("files").getJSONObject(0);
            for(java.util.Iterator<String> keys=dependency.keys();keys.hasNext();){
                String key=keys.next();
                if (!dependency.getString(key).equals(savedFile.getString(key))) throw new AssertionError("Lost " + key);
            }
            if (profiles.requirements(id)!=null || !profiles.requirements(second).clientBuilds.get(0).get("sha256").equals(hash))
                throw new AssertionError("Requirements assigned to wrong world");
            reject(new JSONObject(extended.toString()).put("version",1).toString().getBytes(StandardCharsets.UTF_8));
            for (String url : new String[]{"http://example.org/math.zip","https://dev.local/archive","https://a:b@example.org/s","https://127.1/file"}) {
                dependency.put("url",url);reject(extended.toString().getBytes(StandardCharsets.UTF_8));
            }
            dependency.remove("url");
            dependency.put("target","libs/../server");
            reject(extended.toString().getBytes(StandardCharsets.UTF_8));
        } finally {
            SessionArchive.removeTree(base);
        }
    }
}
