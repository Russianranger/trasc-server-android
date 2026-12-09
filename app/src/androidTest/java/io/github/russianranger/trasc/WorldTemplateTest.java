package io.github.russianranger.trasc;

import android.content.Context;
import android.net.Uri;

import org.json.JSONObject;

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
            reject(new byte[16 * 1024 + 1]);

            String id = WorldTemplate.create(profiles, preview);
            profiles.reload();
            if (!"world1".equals(id) || !"Frost Keep".equals(profiles.displayName(id)) ||
                    !"traditional".equals(profiles.family(id)) || !"hailstone".equals(profiles.clientKind(id)) ||
                    !recipe.getString("repo").equals(profiles.repo(id)) || !"main".equals(profiles.ref(id)))
                throw new AssertionError("Confirmed recipe must create the named slot with its client and source");
        } finally {
            SessionArchive.removeTree(base);
        }
    }
}
