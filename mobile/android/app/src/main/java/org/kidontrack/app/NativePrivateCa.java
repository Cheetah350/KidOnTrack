package org.kidontrack.app;

import java.io.ByteArrayInputStream;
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

/** An isolated trust context for a native health probe, not Chromium/WebView trust. */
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

    HttpsURLConnection openHealth() throws GeneralSecurityException, IOException {
        ca.checkValidity();
        HttpsURLConnection connection=(HttpsURLConnection)URI.create(origin+"/api/health").toURL().openConnection(Proxy.NO_PROXY);
        connection.setSSLSocketFactory(sockets);
        // Keep the platform HTTPS hostname verifier. No redirects, global CA
        // changes, custom hostname override, or WebView SSL exception handling.
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(5000);connection.setReadTimeout(5000);
        connection.setUseCaches(false);
        return connection;
    }
}
