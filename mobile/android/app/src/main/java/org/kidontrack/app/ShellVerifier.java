package org.kidontrack.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import org.bouncycastle.crypto.params.Ed25519PublicKeyParameters;
import org.bouncycastle.crypto.signers.Ed25519Signer;
import java.util.Base64;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Independent verification primitive. Not a WebView loader or a trust-pin source. */
public final class ShellVerifier {
    private static final String FORMAT = "kidontrack-web-shell-ed25519-v1";
    private static final long LIMIT = 8L * 1024 * 1024;
    private ShellVerifier() {}

    public static final class Asset {
        public final String url, sha256;
        public final long bytes;
        public Asset(String url, long bytes, String sha256) {
            this.url = url; this.bytes = bytes; this.sha256 = sha256;
        }
    }

    /** Caller must supply streams from an immutable, isolated staged shell, not live navigation. */
    public interface Source { InputStream open(String url) throws IOException; }

    private static boolean hex64(String value) { return value != null && value.matches("[0-9a-f]{64}"); }
    private static byte[] unhex(String value) {
        byte[] result = new byte[value.length() / 2];
        for (int i = 0; i < result.length; i++) result[i] = (byte) Integer.parseInt(value.substring(i*2, i*2+2), 16);
        return result;
    }
    private static String hex(byte[] value) {
        StringBuilder out = new StringBuilder(value.length*2);
        for (byte b : value) out.append(Character.forDigit((b & 255) >>> 4,16)).append(Character.forDigit(b & 15,16));
        return out.toString();
    }
    private static String hash(byte[] bytes) throws GeneralSecurityException {
        return hex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }
    // Same bounded ASCII grammar as the Python signer/exporter and native ports.
    private static boolean safeUrl(String url) {
        if (url == null || url.length() > 1024 || !url.matches("/[A-Za-z0-9_./?=&-]*")) return false;
        int q = url.indexOf('?');
        String path = q < 0 ? url : url.substring(0,q);
        if (q >= 0 && (q == url.length()-1 || url.indexOf('?',q+1) >= 0)) return false;
        if (path.equals("/") || path.equals("/manifest.webmanifest")) return q < 0;
        if (!path.startsWith("/static/")) return false;
        for (String part : path.substring(8).split("/",-1))
            if (part.isEmpty() || part.equals(".") || part.equals("..")) return false;
        return true;
    }

    // Map exact public URLs to the signer's physical static-tree paths.
    private static String physicalPath(String url) {
        String path = url.split("\\?",2)[0];
        if (path.equals("/")) return "index.html";
        if (path.equals("/manifest.webmanifest")) return "manifest.webmanifest";
        return path.substring(8);
    }

    private static String identity(Asset[] assets, String workerHash) throws GeneralSecurityException {
        if (assets.length < 1 || assets.length > 256 || !hex64(workerHash)) throw new IllegalArgumentException();
        Set<String> seen = new HashSet<>(), files = new HashSet<>();
        long total = 0;
        StringBuilder json = new StringBuilder("{\"assets\":[");
        for (Asset a : assets) {
            if (a == null || !safeUrl(a.url) || !hex64(a.sha256) || a.bytes < 0 || a.bytes > LIMIT-total || !seen.add(a.url) || !files.add(physicalPath(a.url)))
                throw new IllegalArgumentException();
            total += a.bytes;
            if (seen.size() > 1) json.append(',');
            json.append("{\"bytes\":").append(a.bytes).append(",\"sha256\":\"").append(a.sha256)
                .append("\",\"url\":\"").append(a.url).append("\"}");
        }
        if (!seen.contains("/")) throw new IllegalArgumentException();
        json.append("],\"protocol\":1,\"worker_sha256\":\"").append(workerHash).append("\"}");
        return hash(json.toString().getBytes(StandardCharsets.US_ASCII));
    }

    private static boolean matches(InputStream stream, long max, long exact, String expected) throws IOException, GeneralSecurityException {
        if (stream == null) return false;
        try (InputStream input = stream) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[8192];
            long total = 0;
            for (int n; (n = input.read(buffer)) != -1;) {
                if (n <= 0 || n > max-total) return false;
                total += n; digest.update(buffer,0,n);
            }
            return (exact < 0 || total == exact) && expected.equals(hex(digest.digest()));
        }
    }

    /** Pins must originate from a trusted native distribution, never the candidate server. */
    public static boolean verify(List<Asset> inventory, String workerHash, String format, String declaredBundle,
                                 String declaredKey, String signature, byte[] rawKey, String expectedKey,
                                 String expectedBundle, Source source) {
        try {
            if (inventory == null || inventory.size() < 1 || inventory.size() > 256 || rawKey == null || rawKey.length != 32 ||
                !FORMAT.equals(format) || !hex64(expectedBundle) || !hex64(expectedKey) ||
                !expectedBundle.equals(declaredBundle) || !expectedKey.equals(declaredKey) || source == null ||
                signature == null || signature.length() != 88) return false;
            byte[] key = rawKey.clone();
            Asset[] assets = inventory.toArray(new Asset[0]);
            if (!expectedKey.equals(hash(key)) || !expectedBundle.equals(identity(assets,workerHash))) return false;
            byte[] sig = Base64.getDecoder().decode(signature);
            if (sig.length != 64 || !signature.equals(Base64.getEncoder().encodeToString(sig))) return false;
            // Lightweight implementation: no platform Ed25519 dependency or
            // registration/replacement of the system security provider.
            Ed25519Signer verifier = new Ed25519Signer();
            verifier.init(false,new Ed25519PublicKeyParameters(key,0));
            byte[] domain = "KidOnTrack web shell signature v1\0".getBytes(StandardCharsets.US_ASCII);
            byte[] identity = unhex(expectedBundle);
            verifier.update(domain,0,domain.length);
            verifier.update(identity,0,identity.length);
            if (!verifier.verifySignature(sig)) return false;
            for (Asset a : assets) if (!matches(source.open(a.url),a.bytes,a.bytes,a.sha256)) return false;
            // Source must expose the raw worker, not the server's BUNDLE_ID-prefixed response.
            return matches(source.open("/sw.js"),LIMIT,-1,workerHash);
        } catch (IOException | GeneralSecurityException | RuntimeException rejected) {
            return false;
        }
    }
}
