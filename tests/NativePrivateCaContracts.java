package org.kidontrack.app;

import java.io.InputStream;
import java.net.InetAddress;
import java.net.Socket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HexFormat;
import javax.net.ssl.*;

public class NativePrivateCaContracts {
    private interface Checked {void run() throws Exception;}
    private static void require(boolean value,String label){if(!value)throw new AssertionError(label);}
    private static void reject(Checked work,String label) throws Exception {
        try{work.run();}catch(java.security.GeneralSecurityException|IllegalArgumentException expected){return;}
        throw new AssertionError(label);
    }
    private static String pin(byte[] bytes) throws Exception {return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));}
    private static SSLContext server(Path path) throws Exception {
        KeyStore store=KeyStore.getInstance("PKCS12");
        try(InputStream in=Files.newInputStream(path)){store.load(in,"fixture".toCharArray());}
        KeyManagerFactory managers=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        managers.init(store,"fixture".toCharArray());
        SSLContext context=SSLContext.getInstance("TLS");context.init(managers.getKeyManagers(),null,null);return context;
    }
    private static boolean handshake(SSLContext server,SSLSocketFactory client,String hostname) throws Exception {
        try(SSLServerSocket listener=(SSLServerSocket)server.getServerSocketFactory().createServerSocket(0,1,InetAddress.getLoopbackAddress())){
            listener.setSoTimeout(5000);
            Thread peer=new Thread(()->{
                try(SSLSocket socket=(SSLSocket)listener.accept()){socket.setSoTimeout(5000);socket.startHandshake();}
                catch(java.io.IOException expected){}
            });peer.start();
            boolean accepted;
            try(Socket tcp=new Socket(InetAddress.getLoopbackAddress(),listener.getLocalPort());
                SSLSocket socket=(SSLSocket)client.createSocket(tcp,hostname,listener.getLocalPort(),true)){
                socket.setSoTimeout(5000);SSLParameters params=socket.getSSLParameters();
                params.setEndpointIdentificationAlgorithm("HTTPS");socket.setSSLParameters(params);
                try{socket.startHandshake();accepted=true;}catch(SSLException expected){accepted=false;}
            }
            peer.join(6000);require(!peer.isAlive(),"fixture thread stopped");return accepted;
        }
    }
    public static void main(String[] args) throws Exception {
        Path dir=Path.of(args[0]);byte[] ca=Files.readAllBytes(dir.resolve("ca.der")),other=Files.readAllBytes(dir.resolve("other.der"));
        byte[] leaf=Files.readAllBytes(dir.resolve("leaf.der")),expired=Files.readAllBytes(dir.resolve("expired.der"));
        String good="https://fixture.home.arpa:8443",fingerprint=pin(ca);
        NativePrivateCa trust=NativePrivateCa.enroll(good,ca,fingerprint);
        require(trust.origin().equals(good),"exact origin");
        byte[] record=trust.enrollmentRecord();
        require(NativePrivateCa.restore(good,record,fingerprint).origin().equals(good),"record round trip");
        reject(()->NativePrivateCa.restore("https://other.home.arpa:8443",record,fingerprint),"record wrong origin");
        reject(()->NativePrivateCa.restore(good,record,"0".repeat(64)),"record wrong pin");
        reject(()->NativePrivateCa.restore(good,Arrays.copyOf(record,record.length-1),fingerprint),"record truncated");
        reject(()->NativePrivateCa.restore(good,Arrays.copyOf(record,record.length+1),fingerprint),"record trailing bytes");
        byte[] corrupted=record.clone();corrupted[0]=0;
        reject(()->NativePrivateCa.restore(good,corrupted,fingerprint),"record format");
        byte[] wrongDer=record.clone();wrongDer[wrongDer.length-1]^=1;
        reject(()->NativePrivateCa.restore(good,wrongDer,fingerprint),"record tampered CA");
        reject(()->NativePrivateCa.restore(good,new byte[70000],fingerprint),"record oversized");
        HttpsURLConnection probe=trust.openHealth();
        require(probe.getURL().toString().equals(good+"/api/health"),"fixed endpoint");
        require(!probe.getInstanceFollowRedirects()&&!probe.getUseCaches(),"no redirects or cache");
        require(probe.getHostnameVerifier()==HttpsURLConnection.getDefaultHostnameVerifier(),"platform hostname verifier");
        require(probe.getSSLSocketFactory()!=HttpsURLConnection.getDefaultSSLSocketFactory(),"isolated factory");
        reject(()->NativePrivateCa.enroll(good,ca,"0".repeat(64)),"wrong pin");
        reject(()->NativePrivateCa.enroll(good,leaf,pin(leaf)),"leaf as CA");
        reject(()->NativePrivateCa.enroll(good,expired,pin(expired)),"expired CA");
        byte[] trailing=Arrays.copyOf(ca,ca.length+1);
        reject(()->NativePrivateCa.enroll(good,trailing,pin(trailing)),"trailing bytes");
        for(String bad:new String[]{"http://fixture.home.arpa","https://fixture.example","https://127.0.0.1",good+"/api/health",good+"?x=1",good+"/#pair=x"})
            reject(()->NativePrivateCa.enroll(bad,ca,fingerprint),"unsafe origin");
        SSLContext server=server(dir.resolve("server.p12"));
        require(handshake(server,probe.getSSLSocketFactory(),"fixture.home.arpa"),"trusted chain and name");
        require(!handshake(server,probe.getSSLSocketFactory(),"wrong.home.arpa"),"hostname mismatch");
        require(!handshake(server,NativePrivateCa.enroll(good,other,pin(other)).openHealth().getSSLSocketFactory(),"fixture.home.arpa"),"wrong CA");
        SSLContext expiredServer=server(dir.resolve("expired-server.p12"));
        require(!handshake(expiredServer,probe.getSSLSocketFactory(),"fixture.home.arpa"),"expired leaf rejected with valid issuer");
        SSLContext rotatedServer=server(dir.resolve("rotated-server.p12"));
        require(!handshake(rotatedServer,probe.getSSLSocketFactory(),"fixture.home.arpa"),"old issuer cannot authorize rotated server");
        NativePrivateCa renewed=NativePrivateCa.enroll(good,other,pin(other));
        NativePrivateCa restored=NativePrivateCa.restore(good,renewed.enrollmentRecord(),pin(other));
        HttpsURLConnection renewedProbe=restored.openHealth();
        require(handshake(rotatedServer,renewedProbe.getSSLSocketFactory(),"fixture.home.arpa"),"explicit renewed issuer accepted");
        require(!handshake(server,renewedProbe.getSSLSocketFactory(),"fixture.home.arpa"),"renewed trust excludes old issuer");
        reject(()->NativePrivateCa.restore(good,renewed.enrollmentRecord(),fingerprint),"renewed record rejects old pin");
        renewedProbe.disconnect();
        HttpsURLConnection api=trust.openApi("/api/me?day=2026-12-04");
        require(api.getURL().toString().equals(good+"/api/me?day=2026-12-04"),"scoped API endpoint");
        require(!api.getInstanceFollowRedirects()&&!api.getUseCaches(),"API redirects/cache denied");
        reject(()->trust.openApi("/api/../static/app.js"),"API traversal");
        reject(()->trust.openApi("https://elsewhere.invalid/api/me"),"foreign API");
        api.disconnect();
        probe.disconnect();
        System.out.println("Native private CA and enrollment record: PASS (OpenJDK loopback TLS)");
    }
}
