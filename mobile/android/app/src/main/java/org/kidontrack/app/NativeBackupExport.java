package org.kidontrack.app;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.webkit.CookieManager;
import androidx.webkit.JavaScriptReplyProxy;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Proxy;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/** Explicit full-parent export from the verified root document. No bytes or
 * credentials cross the JS bridge; the only destination is Android SAF. */
final class NativeBackupExport {
    private static final String ROUTE = "/api/backup/export";
    private static File cache;
    private static boolean prepared;
    private static synchronized File prepare(Activity activity) throws IOException {
        if (!prepared) {
            File dir = new File(activity.getCacheDir(), "kot-backup-export");
            if ((!dir.isDirectory() && !dir.mkdir()) || Files.isSymbolicLink(dir.toPath())) throw new IOException();
            File[] files = dir.listFiles();
            if (files == null) throw new IOException();
            for (File file : files) {
                if (!file.getName().matches("kot-backup-[0-9]+\\.sqlite3") || !file.isFile() ||
                    Files.isSymbolicLink(file.toPath()) || !file.delete()) throw new IOException();
            }
            cache=dir;prepared=true;
        }
        return cache;
    }
    static void cleanupAfterRestart(Activity activity) {
        try { prepare(activity); } catch (IOException ignored) { /* refuse export later; do not erase unknown files */ }
    }
    private final MainActivity host;
    private final String origin;
    private final NativePrivateCa trust;
    private final boolean privateMode;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private boolean committed,closed;
    private Job job;
    private static final class Job {
        final long id,userId;
        final String session;
        final JavaScriptReplyProxy reply;
        final AtomicBoolean cancelled=new AtomicBoolean();
        File file;
        long size;
        boolean picking;
        int requestCode;
        Job(long id,long userId,String session,JavaScriptReplyProxy reply) {
            this.id=id;this.userId=userId;this.session=session;this.reply=reply;
        }
    }
    private static final class Unauthorized extends IOException {}
    NativeBackupExport(MainActivity host,String origin,NativePrivateCa trust,boolean privateMode) {
        this.host=host;this.origin=origin;this.trust=trust;this.privateMode=privateMode;
    }
    void navigationStarted(){committed=false;cancel();}
    void navigationCommitted(){if(!closed)committed=true;}
    void cancel(){
        if(job==null)return;
        Job j=job;j.cancelled.set(true);
        if(j.picking){
            host.finishActivity(j.requestCode);
            // Keep the reservation until Android returns the picker result.
            // A late result must never be assigned to a subsequent export.
        }
    }
    void close(){
        closed=true;committed=false;
        if(job!=null&&job.picking){
            Job j=job;j.cancelled.set(true);host.finishActivity(j.requestCode);finish(j,"cancelled");
        }else cancel();
        worker.shutdown();
    }
    private static long positive(Object value) throws IOException {
        if(!(value instanceof Integer||value instanceof Long))throw new IOException();
        long n=((Number)value).longValue();
        if(n<1||n>9_007_199_254_740_991L)throw new IOException();
        return n;
    }
    private String session() {
        return NativeApiPolicy.session(CookieManager.getInstance().getCookie(origin+"/"));
    }
    private boolean current(Job j){
        try {
            return !closed&&committed&&job==j&&!j.cancelled.get()&&!host.isFinishing()&&!host.isDestroyed()&&
                !NativeCookieGate.busy()&&Objects.equals(session(),j.session);
        } catch(Exception e){return false;}
    }
    private static void send(JavaScriptReplyProxy reply,long id,String status){
        try{reply.postMessage(new JSONObject().put("id",id).put("status",status).toString());}catch(Exception ignored){}
    }
    void receive(String data,JavaScriptReplyProxy reply){
        long id=-1;
        try{
            if(closed||!committed||data==null||data.length()>256)throw new IOException();
            JSONObject value=new JSONObject(data);
            if("cancel".equals(value.opt("kind"))&&value.length()==1){cancel();return;}
            id=positive(value.opt("id"));
            long userId=positive(value.opt("userId"));
            if(!"export".equals(value.opt("kind"))||value.length()!=3||job!=null||
                (privateMode&&trust==null)||NativeCookieGate.busy())throw new IOException();
            String token=session();
            if(!NativeApiPolicy.token(token)){send(reply,id,"unauthorized");return;}
            Job j=new Job(id,userId,token,reply);job=j;
            worker.execute(()->{
                try{
                    File root=prepare(host);
                    download(j,root);
                    check(j);
                    ui.post(()->choose(j));
                }catch(Unauthorized e){ui.post(()->finish(j,"unauthorized"));}
                catch(Exception e){ui.post(()->finish(j,j.cancelled.get()?"cancelled":"failed"));}
            });
        }catch(Exception e){if(id>0)send(reply,id,"failed");}
    }
    private HttpsURLConnection request(Job j,String path,int timeout) throws Exception {
        if(j.cancelled.get()||java.net.CookieHandler.getDefault()!=null)throw new IOException();
        HttpsURLConnection c=trust==null?
            (HttpsURLConnection)NativeApiPolicy.endpoint(origin,path).toURL().openConnection(Proxy.NO_PROXY):trust.openApi(path);
        try{
            c.setInstanceFollowRedirects(false);c.setConnectTimeout(5000);c.setReadTimeout(timeout);c.setUseCaches(false);
            c.setRequestMethod("POST");c.setDoOutput(true);
            c.setRequestProperty("Accept-Encoding","identity");
            c.setRequestProperty("Origin",origin);c.setRequestProperty("X-KidOnTrack","1");
            c.setRequestProperty("Cookie",NativeApiPolicy.COOKIE+"="+j.session);
            c.setRequestProperty("Content-Type","application/json");
            byte[] body=("{\"user_id\":"+j.userId+"}").getBytes(StandardCharsets.US_ASCII);
            c.setFixedLengthStreamingMode(body.length);
            try(OutputStream out=c.getOutputStream()){out.write(body);}
            return c;
        }catch(Exception e){c.disconnect();throw e;}
    }
    private void download(Job j,File root)throws Exception{
        long deadline=SystemClock.elapsedRealtime()+15*60*1000L;
        HttpsURLConnection c=request(j,ROUTE,120000);
        try{
            int status=c.getResponseCode();
            if(status==401)throw new Unauthorized();
            j.size=NativeBackupFile.length(status,c.getHeaderField("Content-Type"),c.getHeaderField("Content-Length"),
                c.getHeaderField("Content-Encoding"),c.getHeaderField("Set-Cookie")!=null,root.getUsableSpace());
            j.file=File.createTempFile("kot-backup-", ".sqlite3",root);
            c.setReadTimeout(30000);
            try(InputStream in=c.getInputStream();FileOutputStream out=new FileOutputStream(j.file)){
                NativeBackupFile.copy(in,out,j.size,()->!j.cancelled.get()&&SystemClock.elapsedRealtime()<deadline);
                out.getFD().sync();
            }
            if(j.file.length()!=j.size)throw new IOException();
        }finally{c.disconnect();}
    }
    private void check(Job j)throws Exception{
        HttpsURLConnection c=request(j,ROUTE+"/check",8000);
        try{
            int status=c.getResponseCode();
            if(status==401)throw new Unauthorized();
            if(status!=204||c.getHeaderField("Set-Cookie")!=null||j.cancelled.get())throw new IOException();
        }finally{c.disconnect();}
    }
    private void choose(Job j){
        if(!current(j)){finish(j,"cancelled");return;}
        try{
            Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/octet-stream");
            intent.putExtra(Intent.EXTRA_TITLE,"KidOnTrack.sqlite3");
            intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            j.requestCode=host.allocateDocumentRequest();j.picking=true;
            host.startActivityForResult(intent,j.requestCode);
        }catch(Exception e){finish(j,"failed");}
    }
    void result(int requestCode,int result,Intent data){
        Job j=job;
        if(j==null||!j.picking||j.requestCode!=requestCode)return;
        j.picking=false;
        Uri uri=data==null?null:data.getData();
        if(result!=Activity.RESULT_OK||!current(j)){finish(j,"cancelled");return;}
        if(uri==null||!"content".equals(uri.getScheme())){finish(j,"failed");return;}
        // Reconfirm the exact parent after a potentially long picker delay,
        // before any private bytes are sent to the selected document provider.
        worker.execute(()->{
            try{
                check(j);
                // CookieManager is thread-safe. Never export under a changed
                // WebView session, even if the old server session still exists.
                if(!Objects.equals(session(),j.session)||j.cancelled.get())throw new IOException();
                try(InputStream in=new FileInputStream(j.file);
                    OutputStream out=host.getContentResolver().openOutputStream(uri,"wt")){
                    if(out==null)throw new IOException();
                    NativeBackupFile.copy(in,out,j.size,()->!j.cancelled.get()&&Objects.equals(session(),j.session));
                }
                ui.post(()->finish(j,current(j)?"saved":"cancelled"));
            }catch(Unauthorized e){ui.post(()->finish(j,"unauthorized"));}
            catch(Exception e){ui.post(()->finish(j,j.cancelled.get()?"cancelled":"failed"));}
        });
    }
    private void finish(Job j,String status){
        if(job!=j)return;
        boolean wasCurrent=current(j);
        if(j.file!=null&&!j.file.delete()&&j.file.exists())status="failed";
        job=null;
        if(!closed)send(j.reply,j.id,wasCurrent?status:"cancelled");
    }
}
