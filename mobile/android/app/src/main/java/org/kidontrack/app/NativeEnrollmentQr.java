package org.kidontrack.app;

import java.net.URI;
import java.security.MessageDigest;
import java.util.Base64;

/** One transient enrollment. Never persist or log the incoming text or invitation. */
final class NativeEnrollmentQr {
    static final int LIMIT = 2304;
    final NativePrivateCa trust;
    final String fingerprint;
    final URI invitation;

    private NativeEnrollmentQr(NativePrivateCa trust, String fingerprint, String token) {
        this.trust = trust;
        this.fingerprint = fingerprint;
        invitation = URI.create(trust.origin() + "/" + (token.isEmpty() ? "" : "#pair=" + token));
    }

    static NativeEnrollmentQr parse(String raw) throws Exception {
        if (raw == null || raw.length() > LIMIT || !raw.matches("[!-~]+")) throw new IllegalArgumentException();
        String[] parts = raw.split("\\|", -1);
        if (parts.length != 4 || !"KOT1".equals(parts[0])
                || !parts[2].matches("[A-Za-z0-9+/]+={0,2}")
                || !(parts[3].isEmpty() || parts[3].matches("[A-Za-z0-9_-]{43}"))) {
            throw new IllegalArgumentException();
        }
        byte[] der = Base64.getDecoder().decode(parts[2]);
        if (!Base64.getEncoder().encodeToString(der).equals(parts[2])) throw new IllegalArgumentException();
        StringBuilder pin = new StringBuilder(64);
        for (byte b : MessageDigest.getInstance("SHA-256").digest(der)) {
            pin.append(Character.forDigit((b & 255) >> 4, 16)).append(Character.forDigit(b & 15, 16));
        }
        String fingerprint = pin.toString();
        NativePrivateCa trust = NativePrivateCa.enrollQr(parts[1], der, fingerprint);
        return new NativeEnrollmentQr(trust, fingerprint, parts[3]);
    }
}
