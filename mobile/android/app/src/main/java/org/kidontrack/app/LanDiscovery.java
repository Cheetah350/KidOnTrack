package org.kidontrack.app;

import android.content.Context;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Handler;
import android.os.Looper;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.TreeSet;
import java.util.List;
import java.util.function.Consumer;

/** Foreground, bounded discovery. Results are untrusted hints, never connections. */
final class LanDiscovery {
    private static final String TYPE="_kidontrack._tcp.";
    private final NsdManager manager;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ArrayDeque<NsdServiceInfo> pending=new ArrayDeque<>();
    private final HashSet<String> seen=new HashSet<>();
    private final TreeSet<String> hints=new TreeSet<>();
    private Consumer<List<String>> done;
    private NsdManager.DiscoveryListener listener;
    private boolean running, resolving, started;
    private final Runnable timeout=()->finish(true);

    LanDiscovery(Context context) {
        manager=(NsdManager)context.getSystemService(Context.NSD_SERVICE);
    }

    void start(Consumer<List<String>> completion) {
        if (running) return;
        done=completion;
        running=true;
        listener=new NsdManager.DiscoveryListener() {
            public void onDiscoveryStarted(String type) { main.post(()->{
                started=true;
                if(!running) stopListener();
            }); }
            public void onStartDiscoveryFailed(String type,int code) { main.post(()->finish(true)); }
            public void onStopDiscoveryFailed(String type,int code) { }
            public void onDiscoveryStopped(String type) { }
            public void onServiceFound(NsdServiceInfo service) { main.post(()->{
                if(!running||seen.size()>=16||!TYPE.equals(service.getServiceType())
                        ||!seen.add(service.getServiceName())) return;
                pending.add(service);
                resolveNext();
            }); }
            public void onServiceLost(NsdServiceInfo service) { }
        };
        try {
            if(manager==null) { finish(true); return; }
            manager.discoverServices(TYPE,NsdManager.PROTOCOL_DNS_SD,listener);
            main.postDelayed(timeout,8000);
        } catch (RuntimeException ex) { finish(true); }
    }

    @SuppressWarnings("deprecation")
    private void resolveNext() {
        if(!running||resolving||pending.isEmpty())return;
        NsdServiceInfo next=pending.remove();
        resolving=true;
        try {
            manager.resolveService(next,new NsdManager.ResolveListener() {
                public void onResolveFailed(NsdServiceInfo service,int code) { main.post(()->advance(null)); }
                public void onServiceResolved(NsdServiceInfo service) { main.post(()->advance(service)); }
            });
        } catch(RuntimeException ex) {
            resolving=false;
            resolveNext();
        }
    }

    @SuppressWarnings("deprecation")
    private void advance(NsdServiceInfo service) {
        resolving=false;
        if(!running)return;
        if(service!=null) {
            byte[] version=service.getAttributes().get("v"), raw=service.getAttributes().get("origin");
            InetAddress address=service.getHost();
            if(version!=null && version.length==1 && version[0]=='1' && raw!=null && raw.length<=240 && address!=null) {
                String hint=PrivateOrigin.discoveryHint(new String(raw,StandardCharsets.US_ASCII),
                    address.getHostAddress(),service.getPort());
                if(hint!=null) hints.add(hint);
            }
        }
        resolveNext();
    }

    private void stopListener() {
        if(started&&manager!=null&&listener!=null) {
            try {manager.stopServiceDiscovery(listener);}catch(RuntimeException ignored){}
            started=false;
        }
    }

    void cancel() { finish(false); }

    private void finish(boolean deliver) {
        if(!running)return;
        running=false;
        main.removeCallbacks(timeout);
        stopListener();
        pending.clear();
        Consumer<List<String>> callback=done;
        done=null;
        if(deliver&&callback!=null) callback.accept(new ArrayList<>(hints));
    }
}
