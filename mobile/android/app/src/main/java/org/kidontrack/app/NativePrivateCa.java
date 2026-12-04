package org.kidontrack.app;

import java.io.ByteArrayInputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.io.IOException;
import java.net.Proxy;
import java.net.URI;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.Locale;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManagerFactory;

/** An isolated trust context for the native API, not Chromium/WebView trust. */
final class NativePrivateCa {
    private final String origin;
    private final X509Certificate ca;
    private final SSLSocketFactory sockets;

    private NativePrivateCa(String origin, X509Certificate ca, SSLSocketFactory sockets) {
        this.origin=origin;this.ca=ca;this.sockets=sockets;
    }

    static NativePrivateCa enroll(String address, byte[] certificate, String expectedSha256)
            throws GeneralSecurityException, IOException {
        URI input=URI.create(address.trim());
        String origin=PrivateOrigin.from(input);
        String host=input.getHost().toLowerCase(Locale.ROOT);
        String path=input.getRawPath();
        if ((!path.isEmpty()&&!path.equals("/"))||input.getRawQuery()!=null||input.getRawFragment()!=null||
                host.length()>253||!(host.endsWith(".local")||host.endsWith(".home.arpa")))
            throw new IllegalArgumentException("Exact local DNS origin required");
        for(String label:host.split("\\.",-1))
            if(!label.matches("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"))throw new IllegalArgumentException("Invalid hostname");
        if(certificate==null||certificate.length<1||certificate.length>65536||expectedSha256==null||
                !expectedSha256.matches("[0-9a-f]{64}"))throw new IllegalArgumentException("Invalid CA or fingerprint");
        byte[] raw=certificate.clone(),expected=new byte[32];
        for(int i=0;i<32;i++)expected[i]=(byte)Integer.parseInt(expectedSha256.substring(i*2,i*2+2),16);
        if(!MessageDigest.isEqual(MessageDigest.getInstance("SHA-256").digest(raw),expected))
            throw new GeneralSecurityException("CA fingerprint mismatch");
        X509Certificate ca=(X509Certificate)CertificateFactory.getInstance("X.509").generateCertificate(new ByteArrayInputStream(raw));
        if(!Arrays.equals(ca.getEncoded(),raw)||ca.getBasicConstraints()<0||
                !ca.getIssuerX500Principal().equals(ca.getSubjectX500Principal()))
            throw new GeneralSecurityException("Expected exactly one self-issued CA certificate");
        ca.checkValidity();
        boolean[] usage=ca.getKeyUsage();
        if(usage!=null&&(usage.length<=5||!usage[5]))throw new GeneralSecurityException("CA cannot sign certificates");
        ca.verify(ca.getPublicKey());
        KeyStore isolated=KeyStore.getInstance(KeyStore.getDefaultType());
        isolated.load(null,null);isolated.setCertificateEntry("family-ca",ca);
        TrustManagerFactory factory=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        factory.init(isolated);
        SSLContext context=SSLContext.getInstance("TLS");
        context.init(null,factory.getTrustManagers(),null);
        return new NativePrivateCa(origin,ca,context.getSocketFactory());
    }

    String origin(){return origin;}

    /**
     * Bounded, versioned storage record for an app-private enrollment.
     * This record is NOT a source of trust: restore requires independently
     * authorized origin and fingerprint. It contains only public CA bytes.
     */
    byte[] enrollmentRecord() throws GeneralSecurityException {
        ca.checkValidity();
        byte[] address=origin.getBytes(StandardCharsets.US_ASCII),der=ca.getEncoded();
        if(address.length<1||address.length>300||der.length<1||der.length>65536)
            throw new GeneralSecurityException("Invalid enrollment record");
        return ByteBuffer.allocate(12+address.length+der.length).putInt(0x4b4f5431)
            .putInt(address.length).put(address).putInt(der.length).put(der).array();
    }

    static NativePrivateCa restore(String expectedOrigin,byte[] record,String expectedSha256)
            throws GeneralSecurityException,IOException {
        if(record==null||record.length<14||record.length>65848)
            throw new GeneralSecurityException("Invalid enrollment record");
        ByteBuffer data=ByteBuffer.wrap(record.clone());
        if(data.getInt()!=0x4b4f5431)throw new GeneralSecurityException("Invalid enrollment record");
        int length=data.getInt();
        if(length<1||length>300||length>data.remaining()-4)
            throw new GeneralSecurityException("Invalid enrollment record");
        byte[] address=new byte[length];data.get(address);
        for(byte b:address)if(b<33||b>126)throw new GeneralSecurityException("Invalid enrollment record");
        String origin=new String(address,StandardCharsets.US_ASCII);
        int size=data.getInt();
        if(size<1||size>65536||size!=data.remaining())
            throw new GeneralSecurityException("Invalid enrollment record");
        byte[] der=new byte[size];data.get(der);
        // Bind to exact independently authorized canonical origin, not merely
        // a matching certificate that may be used for several hosts.
        if(!origin.equals(expectedOrigin))throw new GeneralSecurityException("Enrollment origin mismatch");
        NativePrivateCa trust=enroll(expectedOrigin,der,expectedSha256);
        if(!trust.origin().equals(origin))throw new GeneralSecurityException("Enrollment origin mismatch");
        return trust;
    }

    HttpsURLConnection openHealth() throws GeneralSecurityException, IOException {
        return openApi("/api/health");
    }

    HttpsURLConnection openApi(String target) throws GeneralSecurityException, IOException {
        ca.checkValidity();
        if(java.net.CookieHandler.getDefault()!=null)throw new GeneralSecurityException("Global cookie handler not allowed");
        URI endpoint=NativeApiPolicy.endpoint(origin,target);
        HttpsURLConnection connection=(HttpsURLConnection)endpoint.toURL().openConnection(Proxy.NO_PROXY);
        connection.setSSLSocketFactory(sockets);
        // Keep the platform HTTPS hostname verifier. No redirects, global CA
        // changes, custom hostname override, or WebView SSL exception handling.
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(5000);connection.setReadTimeout(5000);
        connection.setUseCaches(false);
        return connection;
    }
}
