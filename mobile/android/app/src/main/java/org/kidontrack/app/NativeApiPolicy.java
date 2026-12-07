package org.kidontrack.app;

import java.net.URI;
import java.util.Base64;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Arrays;

/** Bounded native API request/session grammar; no browser or network dependency. */
final class NativeApiPolicy {
    static final int MAX_REQUEST=7_100_000, MAX_RESPONSE=16*1024*1024;
    static final String COOKIE="myroutine_session";
    private static IllegalArgumentException invalid(){return new IllegalArgumentException("Native request rejected");}
    static URI endpoint(String origin,String target){
        if(target==null||target.length()>16384||!target.startsWith("/api/")||target.indexOf('#')>=0||target.indexOf('\\')>=0||!target.matches("[!-~]+"))throw invalid();
        URI url=URI.create(origin+target);
        if(!origin.equals(PrivateOrigin.from(url)))throw invalid();
        String path=url.getRawPath();
        if(path==null||!path.matches("/api/[A-Za-z0-9._~/-]+"))throw invalid();
        for(String part:path.substring(5).split("/",-1))if(part.isEmpty()||part.equals(".")||part.equals(".."))throw invalid();
        return url;
    }
    static URI request(String origin,String target,String method,byte[] body,boolean csrf){
        URI url=endpoint(origin,target);
        if(!Arrays.asList("GET","HEAD","POST","PUT","DELETE","PATCH").contains(method))throw invalid();
        if(Arrays.asList("GET","HEAD","DELETE").contains(method)&&body!=null)throw invalid();
        if(!Arrays.asList("GET","HEAD").contains(method)&&!csrf)throw invalid();
        int limit=Arrays.asList("/api/family/import/preview","/api/planner/import/confirm").contains(url.getRawPath())?MAX_REQUEST:1_000_000;
        if(body!=null&&body.length>limit)throw invalid();
        return url;
    }
    static boolean authentication(String method,String path){
        return "POST".equals(method)&&Arrays.asList("/api/login","/api/logout","/api/pairing/redeem").contains(path);
    }
    /** UI-thread reservation. Only the exact reserved request can release it. */
    static final class AuthBarrier {
        private Object reserved;
        boolean admit(Object request,String method,String path,boolean busy,int queuedCount,int queuedBytes,int size){
            boolean auth=authentication(method,path);
            // Only logout may follow previously admitted requests. Login and pairing
            // still require an idle transport. No request may follow an auth reservation.
            if(reserved!=null||(auth&&!"/api/logout".equals(path)&&(busy||queuedCount!=0))||queuedCount>=8||queuedBytes+size>MAX_REQUEST)return false;
            if(auth)reserved=request;
            return true;
        }
        void finish(Object request){if(reserved==request)reserved=null;}
    }
    static boolean token(String value){return value!=null&&value.matches("[A-Za-z0-9_-]{43,128}");}
    static String session(String header){
        if(header==null||header.isEmpty())return null;
        if(header.length()>4096||!header.matches("[ -~]+"))throw invalid();
        String found=null;
        for(String field:header.split(";",-1)){
            String item=field.trim();
            if(!item.startsWith(COOKIE+"="))continue;
            if(found!=null)throw invalid();
            found=item.substring(COOKIE.length()+1);
            if(!token(found))throw invalid();
        }
        return found;
    }
    enum Change{NONE,SET,CLEAR}
    static final class CookieChange{
        final Change kind;final String value;
        CookieChange(Change kind,String value){this.kind=kind;this.value=value;}
    }
    static CookieChange cookie(String header){
        if(header==null)return new CookieChange(Change.NONE,null);
        if(header.length()>2048||!header.matches("[ -~]+"))throw invalid();
        String[] parts=header.split(";",-1);String first=parts[0].trim();
        if(!first.startsWith(COOKIE+"="))throw invalid();
        String value=first.substring(COOKIE.length()+1);if(value.equals("\"\""))value="";
        Map<String,String> attrs=new HashMap<>();
        for(int i=1;i<parts.length;i++){
            String[] pair=parts[i].trim().split("=",2);String key=pair[0].toLowerCase(Locale.ROOT);
            if(key.isEmpty()||attrs.put(key,pair.length==2?pair[1]:"")!=null)throw invalid();
        }
        if(!"/".equals(attrs.get("path"))||!"".equals(attrs.get("secure"))||!"".equals(attrs.get("httponly"))||!"strict".equalsIgnoreCase(attrs.get("samesite"))||
                !Arrays.asList("path","secure","httponly","samesite","max-age","expires").containsAll(attrs.keySet()))throw invalid();
        long age=Long.parseLong(attrs.getOrDefault("max-age","invalid"));
        if(age<=0){if(!value.isEmpty()&&!token(value))throw invalid();return new CookieChange(Change.CLEAR,null);}
        if(age>10L*366*86400||!token(value))throw invalid();
        return new CookieChange(Change.SET,value);
    }
    static byte[] pem(String text){
        if(text==null||text.length()>100000)throw invalid();
        String value=text.trim(),begin="-----BEGIN CERTIFICATE-----",end="-----END CERTIFICATE-----";
        if(!value.startsWith(begin)||!value.endsWith(end))throw invalid();
        String body=value.substring(begin.length(),value.length()-end.length()).replaceAll("[\\r\\n \\t]","");
        if(body.isEmpty()||!body.matches("[A-Za-z0-9+/]+={0,2}"))throw invalid();
        byte[] raw=Base64.getDecoder().decode(body);
        if(raw.length<1||raw.length>65536||!Base64.getEncoder().encodeToString(raw).equals(body))throw invalid();
        return raw;
    }
}
