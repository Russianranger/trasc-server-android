package io.github.russianranger.trasc;

import java.io.IOException;
import java.util.*;

/** Keep native overlay preferences with work trees omitted from a partial restore. */
final class SessionPreferences {
    static <T> Map<String,T> merge(Map<String,T> archived,Map<String,T> current,Collection<String> preserved)throws IOException {
        return merge(archived,current,preserved,Collections.emptyList());
    }
    static <T> Map<String,T> forRestore(Map<String,T> archived,Map<String,T> current,List<String> local,Properties manifest)throws IOException {
        List<String> declared=SessionArchive.archiveProfiles(manifest),preserved=new ArrayList<>(),unregistered=new ArrayList<>();
        for(String id:local)if(!declared.contains(id)||!"true".equals(manifest.getProperty(id+".work")))preserved.add(id);
        for(String id:WorldProfiles.OPTIONAL_IDS)if(!local.contains(id)&&!declared.contains(id))unregistered.add(id+".");
        return merge(archived,current,preserved,unregistered);
    }
    private static <T> Map<String,T> merge(Map<String,T> archived,Map<String,T> current,Collection<String> preserved,List<String> unregistered)throws IOException {
        if(archived.size()>1000||current.size()>1000)throw new IOException("Too many control preferences");
        List<String> prefixes=new ArrayList<>();for(String id:preserved)prefixes.add(WorldProfiles.valid(id)+".");
        Map<String,T> result=new LinkedHashMap<>();
        for(Map.Entry<String,T> e:archived.entrySet())if(!belongs(e.getKey(),prefixes)&&!belongs(e.getKey(),unregistered))result.put(e.getKey(),e.getValue());
        for(Map.Entry<String,T> e:current.entrySet())if(belongs(e.getKey(),prefixes))result.put(e.getKey(),e.getValue());
        if(result.size()>1000)throw new IOException("Too many merged control preferences");return result;
    }
    private static boolean belongs(String key,List<String> prefixes){for(String prefix:prefixes)if(key.startsWith(prefix))return true;return false;}
    private SessionPreferences(){}
}
