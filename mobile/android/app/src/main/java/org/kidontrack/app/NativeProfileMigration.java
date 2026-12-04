package org.kidontrack.app;

import android.app.Activity;
import android.os.Handler;
import android.os.Looper;
import android.webkit.*;
import android.net.http.SslError;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.Collections;

/** Two isolated, network-blocked local documents at the existing HTTPS
 * origin. Never expose the application bridge or load server HTML here. */
final class NativeProfileMigration {
    interface Completion { void finished(boolean success); }
    private final Activity activity;
    private final String origin;
    private final Completion completion;
    private final Handler timer=new Handler(Looper.getMainLooper());
    private WebView view;
    private boolean finished;
    private String script;
    NativeProfileMigration(Activity activity,String origin,Completion completion){
        this.activity=activity;this.origin=origin;this.completion=completion;
    }
    void start(){
        try{
            if(!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)||
                    !origin.equals(PrivateOrigin.from(URI.create(origin)))){finish(false);return;}
            try(InputStream input=activity.getAssets().open("profile-migration.js");ByteArrayOutputStream output=new ByteArrayOutputStream()){
                byte[] buffer=new byte[2048];
                for(int n;(n=input.read(buffer))!=-1;){if(n<=0||output.size()+n>16384)throw new java.io.IOException();output.write(buffer,0,n);}
                script=new String(output.toByteArray(),StandardCharsets.UTF_8);
            }
            if(script.contains("</script")){finish(false);return;}
            ServiceWorkerController controller=ServiceWorkerController.getInstance();
            ServiceWorkerWebSettings worker=controller.getServiceWorkerWebSettings();
            worker.setAllowFileAccess(false);worker.setAllowContentAccess(false);worker.setBlockNetworkLoads(true);
            controller.setServiceWorkerClient(new ServiceWorkerClient(){
                @Override public WebResourceResponse shouldInterceptRequest(WebResourceRequest request){return NativeShellWeb.denied();}
            });
            phase(false);
        }catch(Exception rejected){finish(false);}
    }
    private void phase(boolean verify){
        if(finished)return;
        WebView candidate=new WebView(activity);view=candidate;
        WebSettings settings=candidate.getSettings();
        settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);settings.setBlockNetworkLoads(true);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        candidate.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest request){return NativeShellWeb.denied();}
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest request){return true;}
            @Override public void onReceivedSslError(WebView v,SslErrorHandler handler,SslError error){handler.cancel();finish(false);}
            @Override public void onReceivedError(WebView v,WebResourceRequest request,WebResourceError error){if(request.isForMainFrame())finish(false);}
            @Override public boolean onRenderProcessGone(WebView v,RenderProcessGoneDetail detail){finish(false);return true;}
        });
        WebViewCompat.addWebMessageListener(candidate,"KotMigration",Collections.singleton(origin),(v,message,source,isMain,reply)->{
            if(finished||v!=view||!isMain)return;
            try{
                if(!origin.equals(PrivateOrigin.from(URI.create(source.toString())))||!"clean".equals(message.getData())){finish(false);return;}
                timer.removeCallbacksAndMessages(null);
                // Return from the bridge callback before destroying its renderer.
                timer.post(()->{if(finished)return;close();if(verify)finish(true);else phase(true);});
            }catch(RuntimeException rejected){finish(false);}
        });
        String html="<!doctype html><meta charset=utf-8><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'\"><script>"+script+
                "\n(async()=>{try{const ok=window.isSecureContext&&navigator.serviceWorker&&window.caches&&await cleanExecutableCache("+verify+",navigator.serviceWorker,caches,location.origin);KotMigration.postMessage(ok?'clean':'failed')}catch{KotMigration.postMessage('failed')}})();</script>";
        timer.postDelayed(()->finish(false),15000);
        candidate.loadDataWithBaseURL(origin+"/",html,"text/html","UTF-8",origin+"/");
    }
    private void close(){if(view!=null){WebView old=view;view=null;old.stopLoading();old.destroy();}}
    void cancel(){if(finished)return;finished=true;timer.removeCallbacksAndMessages(null);close();}
    private void finish(boolean success){if(finished)return;cancel();completion.finished(success);}
}
