package org.kidontrack.app;

import java.io.ByteArrayInputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.io.IOException;
import java.net.Proxy;
import java.net.URI;
import java.security.GeneralSecurityException;
import java.security.AlgorithmParameters;
import java.security.interfaces.ECPublicKey;
import java.security.spec.ECGenParameterSpec;
import java.security.spec.ECParameterSpec;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.Locale;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509TrustManager;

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
        return verified(origin,certificate,expectedSha256,false);
    }

    static NativePrivateCa enrollQr(String origin, byte[] certificate, String expectedSha256)
            throws GeneralSecurityException, IOException {
        URI input=URI.create(origin);
        if(certificate==null || certificate.length>1600 || !PrivateOrigin.privateIpv4(input.getHost()) || input.getPort()<1024 ||
                !origin.equals(PrivateOrigin.from(input)))
            throw new IllegalArgumentException("Expected private IPv4 origin and explicit port");
        return verified(origin,certificate,expectedSha256,true);
    }

    private static void checkQrAuthority(X509Certificate ca, String host)
            throws GeneralSecurityException, IOException {
        // The root may be exempt from PKIX path and name constraint checks.
        // Require exactly one critical permitted IPv4 /32 subtree (RFC 5280).
        byte[] constraint={4,16,48,14,(byte)0xa0,12,48,10,(byte)0x87,8,0,0,0,0,-1,-1,-1,-1};
        String[] octets=host.split("\\.");
        for(int i=0;i<4;i++)constraint[10+i]=(byte)Integer.parseInt(octets[i]);
        if(ca.getBasicConstraints()!=0 || ca.getKeyUsage()==null ||
                ca.getCriticalExtensionOIDs()==null || !ca.getCriticalExtensionOIDs().contains("2.5.29.30") ||
                !Arrays.equals(constraint,ca.getExtensionValue("2.5.29.30")) ||
                !(ca.getPublicKey() instanceof ECPublicKey) || !"1.2.840.10045.4.3.2".equals(ca.getSigAlgOID()))
            throw new GeneralSecurityException("Expected constrained local authority");
        AlgorithmParameters parameters=AlgorithmParameters.getInstance("EC");
        parameters.init(new ECGenParameterSpec("secp256r1"));
        ECParameterSpec p256=parameters.getParameterSpec(ECParameterSpec.class);
        ECParameterSpec actual=((ECPublicKey)ca.getPublicKey()).getParams();
        if(!p256.getCurve().equals(actual.getCurve()) || !p256.getGenerator().equals(actual.getGenerator()) ||
                !p256.getOrder().equals(actual.getOrder()) || p256.getCofactor()!=actual.getCofactor())
            throw new GeneralSecurityException("Expected P-256");
    }

    private static NativePrivateCa verified(String origin,byte[] certificate,String expectedSha256,boolean qr)
            throws GeneralSecurityException, IOException {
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
        if(qr)checkQrAuthority(ca,URI.create(origin).getHost());
        ca.verify(ca.getPublicKey());
        KeyStore isolated=KeyStore.getInstance(KeyStore.getDefaultType());
        isolated.load(null,null);isolated.setCertificateEntry("family-ca",ca);
        TrustManagerFactory factory=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        factory.init(isolated);
        SSLContext context=SSLContext.getInstance("TLS");
        TrustManager[] managers=factory.getTrustManagers();
        if(qr){
            if(managers.length!=1 || !(managers[0] instanceof X509TrustManager))
                throw new GeneralSecurityException("Expected platform X509 trust manager");
            managers=new TrustManager[]{new DirectServerTrust((X509TrustManager)managers[0],ca,URI.create(origin).getHost())};
        }
        context.init(null,managers,null);
        return new NativePrivateCa(origin,ca,context.getSocketFactory());
    }

    /** PKIX still runs first. The LAN issuer can only authenticate a direct leaf for this IP. */
    private static final class DirectServerTrust implements X509TrustManager {
        private final X509TrustManager platform;
        private final X509Certificate issuer;
        private final String address;

        DirectServerTrust(X509TrustManager platform, X509Certificate issuer, String address) {
            this.platform = platform;
            this.issuer = issuer;
            this.address = address;
        }
        @Override public X509Certificate[] getAcceptedIssuers() { return platform.getAcceptedIssuers(); }
        @Override public void checkClientTrusted(X509Certificate[] chain, String authType) throws CertificateException {
            throw new CertificateException("Client authentication disabled");
        }
        @Override public void checkServerTrusted(X509Certificate[] chain, String authType) throws CertificateException {
            platform.checkServerTrusted(chain, authType);
            X509Certificate leaf = chain[0];
            issuer.checkValidity();
            leaf.checkValidity();
            if (leaf.getBasicConstraints() >= 0 || !issuer.getSubjectX500Principal().equals(leaf.getIssuerX500Principal())
                    || leaf.getSubjectAlternativeNames() == null
                    || !leaf.getSubjectAlternativeNames().contains(Arrays.asList(7, address)))
                throw new CertificateException("Expected server certificate for enrolled IP");
            try {
                leaf.verify(issuer.getPublicKey());
            } catch (GeneralSecurityException rejected) {
                throw new CertificateException("Expected direct signature by enrolled issuer", rejected);
            }
        }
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
        NativePrivateCa trust=PrivateOrigin.privateIpv4(URI.create(origin).getHost())
            ?enrollQr(expectedOrigin,der,expectedSha256):enroll(expectedOrigin,der,expectedSha256);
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
