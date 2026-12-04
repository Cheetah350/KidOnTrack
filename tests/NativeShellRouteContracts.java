package org.kidontrack.app;

import static org.kidontrack.app.NativeShellRoute.Kind.*;

public class NativeShellRouteContracts {
    static final String ORIGIN="https://family.home.arpa:8443";
    static int count;
    static void check(String address,String method,boolean main,NativeShellRoute.Kind kind,String asset) {
        NativeShellRoute r=NativeShellRoute.decide(ORIGIN,address,method,main);
        if(r.kind!=kind||!java.util.Objects.equals(r.asset,asset))throw new AssertionError(address+" "+method+" "+r.kind);
        count++;
    }
    public static void main(String[] args) {
        check(ORIGIN+"/","GET",true,SIGNED,"/");
        check(ORIGIN+"/#pair=fixture","GET",true,SIGNED,"/");
        check(ORIGIN+"/calendar-oauth?code=fixture&state=fixture","GET",true,SIGNED,"/static/calendar-oauth.html");
        check(ORIGIN+"/static/app.js?v=1","GET",false,SIGNED,"/static/app.js?v=1");
        check(ORIGIN+"/static/app.js?v=wrong","GET",false,SIGNED,"/static/app.js?v=wrong");
        check(ORIGIN+"/manifest.webmanifest","GET",false,SIGNED,"/manifest.webmanifest");
        check(ORIGIN+"/api/me","GET",false,NETWORK,null);
        check(ORIGIN+"/api/login","POST",false,NETWORK,null);
        check(ORIGIN+"/api/offline/v1/replay-safe-v1","POST",false,NETWORK,null);
        check(ORIGIN+"/static/vendor/tesseract/pdf/pdf.min.mjs","GET",false,SIGNED,"/static/vendor/tesseract/pdf/pdf.min.mjs");
        check(ORIGIN+"/static/vendor/tesseract/tesseract.min.js","GET",false,SIGNED,"/static/vendor/tesseract/tesseract.min.js");
        check(ORIGIN+"/static/vendor/tesseract/pdf/pdf.min.mjs?v=1","GET",false,SIGNED,"/static/vendor/tesseract/pdf/pdf.min.mjs?v=1");
        for(String path:new String[]{"/api/../static/app.js","/api/%2e%2e/static/app.js","/api/%2fstatic/app.js","/sw.js","/web-bundle.json","/anything","/static/../api/me","/static/%2e%2e/app.js","/static//app.js","/static/app.js?","/static/app.js?v=a?b","/manifest.webmanifest?v=1","/static/vendor/tesseract/../app.js"})check(ORIGIN+path,"GET",false,DENY,null);
        check(ORIGIN+"/api/me","GET",true,DENY,null);
        check(ORIGIN+"/static/app.js","GET",true,DENY,null);
        check(ORIGIN+"/static/app.js","POST",false,DENY,null);
        check(ORIGIN+"/?unknown=1","GET",true,DENY,null);
        for(String address:new String[]{"http://family.home.arpa:8443/","https://family.home.arpa/","https://other.home.arpa:8443/","https://user@family.home.arpa:8443/","not a URL"})check(address,"GET",false,DENY,null);
        System.out.println("Native signed-shell route contracts: "+count+" PASS");
    }
}
