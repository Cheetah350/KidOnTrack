package org.kidontrack.app;

import java.util.HashMap;
import java.util.Map;

public class NativeAuthResponseContracts {
    static final String LOGIN = "/api/login", PAIR = "/api/pairing/redeem", JSON = "application/json";
    static int checks;
    static Map<String,Object> fixture(String role, Object id) {
        Map<String,Object> user = new HashMap<>(Map.of("role",role,"id",id,"name","Example","language","fr"));
        return new HashMap<>(Map.of("user",user,"today","2026-12-05"));
    }
    @SuppressWarnings("unchecked")
    static Map<String,Object> user(Map<String,Object> body) { return (Map<String,Object>)body.get("user"); }
    static void accept(String path, Map<String,Object> body) {
        NativeResponsePolicy.auth(path,200,JSON,100,body); checks++;
    }
    static void reject(String path,int status,String type,int bytes,Map<String,Object> body) {
        try { NativeResponsePolicy.auth(path,status,type,bytes,body); throw new AssertionError("Invalid response admitted"); }
        catch(IllegalArgumentException expected) { checks++; }
    }
    static void bad(String path,Map<String,Object> body) { reject(path,200,JSON,100,body); }
    public static void main(String[] args) {
        accept(LOGIN,fixture("child",3L)); accept(LOGIN,fixture("parent",4));
        Map<String,Object> scoped=fixture("parent",4); user(scoped).put("scoped",true); accept(LOGIN,scoped);
        for(String role:new String[]{"child","parent"}) {
            Map<String,Object> paired=fixture(role,3); paired.put("paired",true); accept(PAIR,paired); bad(LOGIN,paired);
        }
        for(Object id:new Object[]{true,"3",0,-1,3.5,9_007_199_254_740_992L}) bad(LOGIN,fixture("child",id));
        bad(LOGIN,fixture("guest",3));
        Map<String,Object> v=fixture("child",3); user(v).put("scoped",true); bad(LOGIN,v);
        v=fixture("parent",3); user(v).put("scoped",1); bad(LOGIN,v);
        v=fixture("child",3); user(v).put("name",""); bad(LOGIN,v);
        v=fixture("child",3); user(v).put("language",null); bad(LOGIN,v);
        v=fixture("child",3); v.put("today",false); bad(LOGIN,v);
        bad(PAIR,fixture("child",3)); v=fixture("child",3);v.put("paired",1);bad(PAIR,v);
        scoped.put("paired",true);bad(PAIR,scoped);
        bad(LOGIN,new HashMap<>()); reject(LOGIN,201,JSON,100,fixture("child",3));
        reject(LOGIN,204,JSON,0,null); reject(LOGIN,200,"text/html",100,fixture("child",3));
        reject(LOGIN,200,JSON,NativeResponsePolicy.MAX_AUTH+1,fixture("child",3));
        System.out.println("Android authentication identity policy: "+checks+" contracts PASS (JVM, decoded fields)");
    }
}
