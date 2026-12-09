package io.github.russianranger.trasc;

import org.json.JSONObject;
import org.json.JSONTokener;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Set;

/** A portable world recipe contains public settings only. Opening it never allocates a slot. */
final class WorldTemplate {
    private static final int MAX_BYTES = 16 * 1024;
    private static final Set<String> FIELDS = new HashSet<>(Arrays.asList("version","name","family","client","repo","ref"));

    private WorldTemplate() {}

    private static String field(JSONObject object,String key,boolean optional) throws Exception {
        if(optional && !object.has(key)) return "";
        Object value=object.opt(key);
        if(!(value instanceof String)) throw new IOException("Expected text for template field " + key);
        return (String)value;
    }

    static JSONObject validate(JSONObject value) throws Exception {
        for(Iterator<String> keys=value.keys();keys.hasNext();)
            if(!FIELDS.contains(keys.next())) throw new IOException("Unknown field in world template");
        if(!Integer.valueOf(1).equals(value.opt("version"))) throw new IOException("Choose a version 1 TRASC world template");
        String name=field(value,"name",false),family=field(value,"family",false),client=field(value,"client",false);
        String repo=field(value,"repo",true),ref=field(value,"ref",true);
        // A built-in world can be exported and renamed later in the creation form.
        WorldProfiles.validateName(name);
        WorldProfiles.validateRecipe(family,client,repo,ref);
        JSONObject result=new JSONObject().put("version",1).put("name",name).put("family",family).put("client",client);
        if(!repo.isEmpty()) result.put("repo",repo);
        if(!ref.isEmpty()) result.put("ref",ref);
        return result;
    }

    static String create(WorldProfiles profiles,JSONObject args) throws Exception {
        return profiles.create(field(args,"name",false),field(args,"family",false),field(args,"client",false),
                field(args,"repo",true),field(args,"ref",true));
    }

    static JSONObject read(InputStream in) throws Exception {
        if(in==null) throw new IOException("Cannot open the selected world template");
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        byte[] chunk=new byte[2048];
        int count;
        while((count=in.read(chunk))!=-1){
            if(bytes.size()+count>MAX_BYTES) throw new IOException("Choose a world template smaller than 16 KiB");
            bytes.write(chunk,0,count);
        }
        String json=StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes.toByteArray())).toString();
        JSONTokener parser=new JSONTokener(json);
        Object value=parser.nextValue();
        if(!(value instanceof JSONObject)||parser.nextClean()!=0) throw new IOException("Choose a JSON world template");
        return validate((JSONObject)value);
    }

    static void write(OutputStream out,JSONObject value) throws Exception {
        if(out==null) throw new IOException("Cannot write the selected world template");
        out.write((validate(value).toString(2)+"\n").getBytes(StandardCharsets.UTF_8));
    }
}
