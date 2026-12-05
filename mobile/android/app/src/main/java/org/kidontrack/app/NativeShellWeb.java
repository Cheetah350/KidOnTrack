package org.kidontrack.app;

import android.content.Context;
import android.content.res.AssetManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/** Android adapter. The browser still owns actual HTTPS API requests and cookies. */
final class NativeShellWeb {
    private static final String CSP="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'";
    private NativeShellWeb(){}
    static VerifiedShellStore.LoadedShell load(Context context)throws IOException {
        String hex=BuildConfig.KOT_SHELL_KEY;
        if(!hex.matches("[a-f0-9]{64}"))throw new IOException("Missing release key");
        byte[] key=new byte[32];
        for(int i=0;i<32;i++)key[i]=(byte)Integer.parseInt(hex.substring(i*2,i*2+2),16);
        AssetManager assets=context.getAssets();
        NativeShellPackage.Source source=new NativeShellPackage.Source(){
            public String[] list(String dir)throws IOException{return assets.list("kot-shell"+(dir.isEmpty()?"":"/"+dir));}
            public InputStream open(String name)throws IOException{return assets.open("kot-shell/"+name,AssetManager.ACCESS_STREAMING);}
        };
        return NativeShellBootstrap.open(context.getNoBackupFilesDir().toPath().resolve("verified-shell"),
                context.getCacheDir().toPath(),source,key,BuildConfig.KOT_SHELL_PIN,BuildConfig.KOT_SHELL_BUNDLE);
    }
    private static String mime(String asset){
        String path=asset.split("\\?",2)[0];
        if(path.equals("/")||path.endsWith(".html"))return "text/html";
        if(path.equals("/manifest.webmanifest"))return "application/manifest+json";
        if(path.endsWith(".js")||path.endsWith(".mjs"))return "text/javascript";
        if(path.endsWith(".css"))return "text/css";
        if(path.endsWith(".json"))return "application/json";
        if(path.endsWith(".svg"))return "image/svg+xml";
        if(path.endsWith(".png"))return "image/png";
        if(path.endsWith(".wasm"))return "application/wasm";
        if(path.endsWith(".txt"))return "text/plain";
        return "application/octet-stream";
    }
    private static WebResourceResponse response(int status,String type,byte[] data){
        String encoding=type.startsWith("text/")||type.endsWith("json")||type.equals("image/svg+xml")?"UTF-8":null;
        Map<String,String> headers=new HashMap<>();
        headers.put("Content-Type",type+(encoding==null?"":"; charset=utf-8"));
        headers.put("Cache-Control","no-store");headers.put("Content-Security-Policy",CSP);
        headers.put("X-Content-Type-Options","nosniff");headers.put("X-Frame-Options","DENY");headers.put("Referrer-Policy","no-referrer");
        return new WebResourceResponse(type,encoding,status,status==200?"OK":status==403?"Forbidden":"Service Unavailable",headers,new ByteArrayInputStream(data));
    }
    static WebResourceResponse denied(){return response(403,"text/plain","Unavailable".getBytes(StandardCharsets.UTF_8));}
    static WebResourceResponse intercept(Context context,String origin,VerifiedShellStore.LoadedShell shell,WebResourceRequest request,boolean nativeHttps){
        String scheme=request.getUrl().getScheme();
        // QR images and local download blobs; CSP still governs document use.
        if(!request.isForMainFrame()&&("data".equals(scheme)||"blob".equals(scheme)))return null;
        NativeShellRoute route=NativeShellRoute.decide(origin,request.getUrl().toString(),request.getMethod(),request.isForMainFrame());
        if(route.kind==NativeShellRoute.Kind.NETWORK){
            if(nativeHttps)return denied(); // no browser trust fallback in private mode
            // Ordinary signed-shell API fetches carry the explicit header;
            // a script/image/navigation URL cannot supply it.
            boolean api=request.getRequestHeaders().entrySet().stream().anyMatch(h->
                    "X-KidOnTrack".equalsIgnoreCase(h.getKey())&&"1".equals(h.getValue()));
            return api?null:denied();
        }
        if(route.kind==NativeShellRoute.Kind.DENY)return denied();
        try{
            byte[] data=route.asset.startsWith(NativeOcrIndex.PREFIX)
                ?NativeOcrIndex.read(shell.readAsset(NativeOcrIndex.INDEX),route.asset,
                    name->context.getAssets().open("kot-ocr/"+name,AssetManager.ACCESS_STREAMING))
                :shell.readAsset(route.asset);
            return response(200,mime(route.asset),data);
        }
        catch(IOException rejected){return response(503,"text/plain","Verified resource unavailable".getBytes(StandardCharsets.UTF_8));}
    }
}
