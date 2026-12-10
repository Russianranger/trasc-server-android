package io.github.russianranger.trasc;

import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONTokener;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** A portable world recipe contains public settings only. Opening it never allocates a slot. */
final class WorldTemplate {
    private static final int MAX_BYTES = 192 * 1024;
    private static final List<String> BASE_FIELDS = Arrays.asList("version","name","family","client","repo","ref");

    private WorldTemplate() {}

    private static String field(JSONObject object,String key,boolean optional) throws IOException {
        if(optional && !object.has(key)) return "";
        Object value=object.opt(key);
        if(!(value instanceof String)) throw new IOException("Expected text for template field " + key);
        return (String)value;
    }

    private static List<Map<String,String>> rows(JSONObject requirements, String field, int limit) throws IOException {
        List<Map<String,String>> result=new ArrayList<>();
        if(!requirements.has(field)) return result;
        JSONArray array=requirements.optJSONArray(field);
        if(array==null || array.length()>limit) throw new IOException("Invalid number or type of template " + field);
        for(int i=0; i<array.length(); i++){
            JSONObject item=array.optJSONObject(i);
            if(item==null) throw new IOException("Expected a template record in " + field);
            Map<String,String> entry=new LinkedHashMap<>();
            for(Iterator<String> keys=item.keys(); keys.hasNext();) {
                String key=keys.next();
                entry.put(key,field(item,key,false));
            }
            result.add(entry);
        }
        return result;
    }

    private static WorldRequirements requirements(JSONObject value, String family) throws IOException {
        JSONObject data=value.optJSONObject("requirements");
        if(data==null) throw new IOException("Version 2 templates must include a requirements object");
        for(Iterator<String> keys=data.keys(); keys.hasNext();) {
            String key=keys.next();
            if(!key.equals("files") && !key.equals("client_builds")) throw new IOException("Unknown template requirement: " + key);
        }
        return new WorldRequirements(family,rows(data,"files",WorldRequirements.MAX_FILES),
                rows(data,"client_builds",WorldRequirements.MAX_BUILDS));
    }

    private static JSONArray records(List<Map<String,String>> rows){
        JSONArray result=new JSONArray();
        for(Map<String,String> row : rows) result.put(new JSONObject(row));
        return result;
    }

    static JSONObject requirementsJson(WorldRequirements value) throws Exception {
        return new JSONObject().put("files",records(value.files)).put("client_builds",records(value.clientBuilds));
    }

    static JSONObject validate(JSONObject value) throws Exception {
        Object version=value.opt("version");
        boolean extended=Integer.valueOf(2).equals(version);
        if(!extended && !Integer.valueOf(1).equals(version)) throw new IOException("Choose a version 1 or 2 TRASC world template");
        for(Iterator<String> keys=value.keys();keys.hasNext();) {
            String key=keys.next();
            if(!BASE_FIELDS.contains(key) && !(extended && key.equals("requirements"))) throw new IOException("Unknown field in world template: " + key);
        }
        String name=field(value,"name",false),family=field(value,"family",false),client=field(value,"client",false);
        String repo=field(value,"repo",true),ref=field(value,"ref",true);
        WorldProfiles.validateName(name);
        WorldProfiles.validateRecipe(family,client,repo,ref);
        JSONObject result=new JSONObject().put("version",version).put("name",name).put("family",family).put("client",client);
        if(!repo.isEmpty()) result.put("repo",repo);
        if(!ref.isEmpty()) result.put("ref",ref);
        if(extended) result.put("requirements",requirementsJson(requirements(value,family)));
        return result;
    }

    static String create(WorldProfiles profiles,JSONObject args) throws Exception {
        // The WebView bridge adds a profile token. Only public template fields enter the registry.
        JSONObject value=new JSONObject();
        for(String key:BASE_FIELDS)
            if(args.has(key)) value.put(key,args.get(key));
        if(!value.has("version")) value.put("version",args.has("requirements") ? 2 : 1);
        if(args.has("requirements")) value.put("requirements",args.get("requirements"));
        JSONObject recipe=validate(value);
        String family=recipe.getString("family");
        return profiles.create(recipe.getString("name"),family,recipe.getString("client"),recipe.optString("repo"),recipe.optString("ref"),
                recipe.has("requirements") ? requirements(recipe,family) : null);
    }

    static JSONObject worldRecord(WorldProfiles profiles, String id) throws Exception {
        JSONObject record=new JSONObject().put("id",id).put("name",profiles.displayName(id)).put("family",profiles.family(id))
                .put("client",profiles.clientKind(id)).put("repo",profiles.repo(id)).put("ref",profiles.ref(id));
        WorldRequirements requirements=profiles.requirements(id);
        if(requirements!=null) record.put("version",2).put("requirements",requirementsJson(requirements));
        return record;
    }

    static JSONObject read(InputStream in) throws Exception {
        if(in==null) throw new IOException("Cannot open the selected world template");
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        byte[] chunk=new byte[4096];
        int count;
        while((count=in.read(chunk))!=-1){
            if(bytes.size()+count>MAX_BYTES) throw new IOException("Choose a world template of at most 192 KiB");
            bytes.write(chunk,0,count);
        }
        String json=StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes.toByteArray())).toString();
        JSONTokener parser=new JSONTokener(json);
        Object value=parser.nextValue();
        if(!(value instanceof JSONObject)||parser.nextClean()!=0) throw new IOException("Choose a JSON world template");
        return validate((JSONObject)value);
    }

    static String fingerprint(InputStream input) throws IOException {
        if (input == null) throw new IOException("Cannot open the selected file");
        java.security.MessageDigest digest = SessionArchive.sha();
        byte[] buffer = new byte[256 * 1024];
        int count;
        while ((count=input.read(buffer)) != -1) {
            if (Thread.currentThread().isInterrupted()) throw new java.io.InterruptedIOException("File fingerprint cancelled");
            digest.update(buffer,0,count);
        }
        return SessionArchive.hex(digest.digest());
    }

    static void write(OutputStream out,JSONObject value) throws Exception {
        if(out==null) throw new IOException("Cannot write the selected world template");
        byte[] bytes=(validate(value).toString(2)+"\n").getBytes(StandardCharsets.UTF_8);
        if(bytes.length>MAX_BYTES) throw new IOException("The world template exceeds 192 KiB");
        out.write(bytes);
    }
}
