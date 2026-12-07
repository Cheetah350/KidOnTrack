package org.kidontrack.app;

import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.webkit.CookieManager;
import androidx.webkit.JavaScriptReplyProxy;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/**
 * Opt-in, signed-shell-only private HTTPS transport. The bridge never returns
 * credentials and never accepts a caller-supplied host, cookie or arbitrary headers.
 * All queue/session state is owned by the UI thread; network work is serialized.
 */
final class NativePrivateTransport {
    private final String origin;
    private final NativePrivateCa trust;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final ArrayDeque<Request> queue=new ArrayDeque<>();
    private final NativeApiPolicy.AuthBarrier authBarrier=new NativeApiPolicy.AuthBarrier();
    private boolean closed,ready,busy;
    private int epoch,queuedBytes;

    NativePrivateTransport(String origin,NativePrivateCa trust){this.origin=origin;this.trust=trust;}
    void navigationStarted(){
        epoch++;ready=false;
        while(!queue.isEmpty()){
            Request discarded=queue.removeFirst();reject(discarded);authBarrier.finish(discarded);
        }
        queuedBytes=0;
    }
    void close(){navigationStarted();closed=true;worker.shutdownNow();}
    boolean idle(){return !busy&&queue.isEmpty()&&!NativeCookieGate.busy();}
    private static final class Request {
        final long id;final String target,method,path;final byte[] body;final boolean auth;
        final JavaScriptReplyProxy reply;final int epoch;final long expires;
        Request(long id,String target,String method,String path,byte[] body,JavaScriptReplyProxy reply,int epoch){
            this.id=id;this.target=target;this.method=method;this.path=path;this.body=body;this.reply=reply;this.epoch=epoch;
            expires=SystemClock.elapsedRealtime()+15000;
            auth=NativeApiPolicy.authentication(method,path);
        }
    }
    private static void send(JavaScriptReplyProxy reply,long id,Object result){
        try{
            JSONObject response=new JSONObject().put("id",id);
            if(result==null)response.put("error","Native HTTPS unavailable");else response.put("result",result);
            reply.postMessage(response.toString());
        }catch(Exception ignored){}
    }
    private static void reject(Request r){send(r.reply,r.id,null);}
    void receive(String data,JavaScriptReplyProxy reply){
        long id=-1;
        try{
            if(closed||data==null||data.length()>2*NativeApiPolicy.MAX_REQUEST+4096)throw new IOException();
            JSONObject value=new JSONObject(data);
            Object rawId=value.get("id");
            if(!(rawId instanceof Integer||rawId instanceof Long))throw new IOException();
            id=((Number)rawId).longValue();
            if(id<1||id>9_007_199_254_740_991L)throw new IOException();
            if("storageReady".equals(value.getString("kind"))){ready=true;send(reply,id,true);return;}
            if(!ready||trust==null||!"fetch".equals(value.getString("kind")))throw new IOException();
            if(!(value.opt("target") instanceof String)||!(value.opt("method") instanceof String)||!(value.opt("csrf") instanceof Boolean))throw new IOException();
            String target=value.getString("target"),method=value.getString("method");
            Object payload=value.get("body");
            if(payload!=JSONObject.NULL&&!(payload instanceof String))throw new IOException();
            byte[] body=payload==JSONObject.NULL?null:((String)payload).getBytes(StandardCharsets.UTF_8);
            URI endpoint=NativeApiPolicy.request(origin,target,method,body,value.getBoolean("csrf"));
            Request request=new Request(id,target,method,endpoint.getRawPath(),body,reply,epoch);
            int size=body==null?0:body.length;
            if(!authBarrier.admit(request,request.method,request.path,busy,queue.size(),queuedBytes,size))throw new IOException();
            queue.addLast(request);queuedBytes+=size;pump();
        }catch(Exception rejected){if(id>0)send(reply,id,null);}
    }
    private void pump(){
        if(closed||busy||queue.isEmpty())return;
        Request request=queue.removeFirst();queuedBytes-=request.body==null?0:request.body.length;
        if(!ready||epoch!=request.epoch||SystemClock.elapsedRealtime()>request.expires){reject(request);finished(request);return;}
        busy=true;
        final String session;
        try{session=NativeApiPolicy.session(CookieManager.getInstance().getCookie(origin+"/"));}
        catch(Exception rejected){reject(request);finished(request);return;}
        worker.execute(()->{
            try{
                Result result=perform(request,session);
                ui.post(()->complete(request,session,result));
            }catch(Exception rejected){ui.post(()->{reject(request);finished(request);});}
        });
    }
    private static final class Result {
        final JSONObject value;final String cookie;
        Result(JSONObject value,String cookie){this.value=value;this.cookie=cookie;}
    }
    private Result perform(Request request,String session)throws Exception{
        HttpsURLConnection c=trust.openApi(request.target);
        try{
            c.setRequestMethod(request.method);
            c.setRequestProperty("Accept","*/*");
            c.setRequestProperty("Origin",origin);
            c.setRequestProperty("X-KidOnTrack","1");
            if(session!=null)c.setRequestProperty("Cookie",NativeApiPolicy.COOKIE+"="+session);
            if(request.body!=null){
                c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");
                c.setFixedLengthStreamingMode(request.body.length);
                try(OutputStream out=c.getOutputStream()){out.write(request.body);}
            }
            int status=c.getResponseCode();
            if(status<200||status>599||(status>=300&&status<400))throw new IOException();
            String cookie=null;
            for(Map.Entry<String,List<String>> h:c.getHeaderFields().entrySet()){
                if(!"Set-Cookie".equalsIgnoreCase(h.getKey()))continue;
                if(cookie!=null||h.getValue().size()!=1)throw new IOException();
                cookie=h.getValue().get(0);
            }
            NativeApiPolicy.CookieChange change=NativeApiPolicy.cookie(cookie);
            boolean renewal="GET".equals(request.method)&&"/api/me".equals(request.path)&&status==200;
            if(change.kind!=NativeApiPolicy.Change.NONE){
                if(status<200||status>=300)throw new IOException();
                if(request.auth){
                    if("/api/logout".equals(request.path)!=(change.kind==NativeApiPolicy.Change.CLEAR))throw new IOException();
                }else if(!renewal||change.kind!=NativeApiPolicy.Change.SET||!Objects.equals(session,change.value))throw new IOException();
            }else if(request.auth&&status>=200&&status<300)throw new IOException();
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            long deadline=SystemClock.elapsedRealtime()+20000;
            try(InputStream in=status>=400?c.getErrorStream():c.getInputStream()){
                if(in!=null){
                    byte[] buffer=new byte[8192];
                    for(int n;(n=in.read(buffer))!=-1;){
                        if(Thread.currentThread().isInterrupted()||SystemClock.elapsedRealtime()>deadline||bytes.size()+n>NativeApiPolicy.MAX_RESPONSE)throw new IOException();
                        bytes.write(buffer,0,n);
                    }
                }
            }
            String type=NativeResponsePolicy.type(request.method,status,c.getHeaderField("Content-Type"),bytes.size(),NativeApiPolicy.MAX_RESPONSE);
            byte[] body=bytes.toByteArray();
            if(request.auth&&change.kind==NativeApiPolicy.Change.SET){
                body=NativeAuthResponse.canonical(request.path,status,type,body);
            }else if(request.auth&&change.kind==NativeApiPolicy.Change.CLEAR){
                // The validated successful deletion cookie also covers
                // bodyless logout; the shared UI consumes JSON.
                status=200;type="application/json";body="{\"ok\":true}".getBytes(StandardCharsets.UTF_8);
            }
            JSONObject value=new JSONObject().put("status",status).put("type",type)
                    .put("body",Base64.getEncoder().encodeToString(body));
            return new Result(value,cookie);
        }finally{c.disconnect();}
    }
    private void complete(Request request,String session,Result result){
        if(closed||epoch!=request.epoch){reject(request);finished(request);return;}
        try{
            CookieManager cookies=CookieManager.getInstance();
            if(!Objects.equals(session,NativeApiPolicy.session(cookies.getCookie(origin+"/"))))throw new IOException();
            if(result.cookie==null){send(request.reply,request.id,result.value);finished(request);return;}
            NativeApiPolicy.CookieChange change=NativeApiPolicy.cookie(result.cookie);
            NativeCookieGate.Lease lease=NativeCookieGate.begin();
            try{cookies.setCookie(origin+"/",result.cookie,ok->{
                try{
                    String expected=change.kind==NativeApiPolicy.Change.CLEAR?null:change.value;
                    if(!Boolean.TRUE.equals(ok)||!Objects.equals(expected,NativeApiPolicy.session(cookies.getCookie(origin+"/"))))throw new IOException();
                    cookies.flush();
                    if(!closed&&epoch==request.epoch)send(request.reply,request.id,result.value);
                    else reject(request);
                }catch(Exception rejected){reject(request);}
                finally{lease.close();finished(request);}
            });}catch(Exception rejected){lease.close();throw rejected;}
        }catch(Exception rejected){reject(request);finished(request);}
    }
    private void finished(Request request){busy=false;authBarrier.finish(request);if(!closed)pump();}
}
