package org.kidontrack.app;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public class NativeApiPolicyContracts {
    static int checks;
    static void require(boolean value){if(!value)throw new AssertionError("native API policy");checks++;}
    static void reject(Runnable action){try{action.run();throw new AssertionError("accepted invalid request");}catch(IllegalArgumentException expected){checks++;}}
    public static void main(String[] args){
        String origin="https://family.home.arpa:8443",token="a".repeat(43),attrs="; HttpOnly; Max-Age=86400; Path=/; SameSite=strict; Secure";
        byte[] body="{}".getBytes(StandardCharsets.UTF_8);
        require(NativeApiPolicy.request(origin,"/api/me?x=a%20b","GET",null,false).toString().equals(origin+"/api/me?x=a%20b"));
        require(NativeApiPolicy.request(origin,"/api/occurrences/1","PUT",body,true).toString().endsWith("/api/occurrences/1"));
        for(String path:new String[]{"https://evil.invalid/api/me","//evil.invalid/api/me","/api/../static/app.js","/api/%2e%2e/static/app.js","/api/%2fme","/api//me","/api/me#x","/api/me\\x","/api/","/api/me/","/api/me?x=hello world"})reject(()->NativeApiPolicy.request(origin,path,"GET",null,false));
        reject(()->NativeApiPolicy.request(origin,"/api/me","GET",body,true));
        reject(()->NativeApiPolicy.request(origin,"/api/me","PUT",body,false));
        reject(()->NativeApiPolicy.request(origin,"/api/me","DELETE",body,true));
        reject(()->NativeApiPolicy.request(origin,"/api/me","CONNECT",null,true));
        reject(()->NativeApiPolicy.request(origin,"/api/me","PUT",new byte[1_000_001],true));
        require(NativeApiPolicy.request(origin,"/api/family/import/preview","POST",new byte[7_100_000],true)!=null);
        reject(()->NativeApiPolicy.request(origin,"/api/family/import/preview","POST",new byte[7_100_001],true));
        require(NativeApiPolicy.session("other=fixture; myroutine_session="+token).equals(token));
        require(NativeApiPolicy.session(null)==null);
        reject(()->NativeApiPolicy.session("myroutine_session="+token+"; myroutine_session="+token));
        reject(()->NativeApiPolicy.session("myroutine_session=bad"));
        require(NativeApiPolicy.cookie("myroutine_session="+token+attrs).kind==NativeApiPolicy.Change.SET);
        require(NativeApiPolicy.cookie("myroutine_session=\"\"; expires=Fri, 04 Dec 2026 22:00:00 GMT; HttpOnly; Max-Age=0; Path=/; SameSite=strict; Secure").kind==NativeApiPolicy.Change.CLEAR);
        require(NativeApiPolicy.cookie(null).kind==NativeApiPolicy.Change.NONE);
        for(String bad:new String[]{"other="+token+attrs,"myroutine_session=short"+attrs,"myroutine_session="+token+attrs+"; Domain=home.arpa","myroutine_session="+token+attrs+"; Secure","myroutine_session="+token+attrs.replace("; Secure",""),"myroutine_session="+token+attrs.replace("HttpOnly; ",""),"myroutine_session="+token+attrs.replace("strict","lax"),"myroutine_session="+token+attrs.replace("86400","9999999999")})reject(()->NativeApiPolicy.cookie(bad));
        String pem="-----BEGIN CERTIFICATE-----\nAQID\n-----END CERTIFICATE-----";
        require(Arrays.equals(NativeApiPolicy.pem(pem),new byte[]{1,2,3}));
        reject(()->NativeApiPolicy.pem(pem+pem));reject(()->NativeApiPolicy.pem("AQID"));reject(()->NativeApiPolicy.pem(pem.replace("AQID","AQID%")));
        System.out.println("Native API and enrollment input contracts: "+checks+" PASS");
    }
}
