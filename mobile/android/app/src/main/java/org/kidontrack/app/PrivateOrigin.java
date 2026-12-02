package org.kidontrack.app;

import java.net.URI;
import java.util.Locale;

final class PrivateOrigin {
    private PrivateOrigin() {}

    static String from(URI url) {
        String host = url.getHost();
        int port = url.getPort();
        if (!"https".equalsIgnoreCase(url.getScheme()) || host == null
                || host.contains(":") || url.getRawUserInfo() != null
                || port == 0 || port > 65535) {
            throw new IllegalArgumentException();
        }
        return "https://" + host.toLowerCase(Locale.ROOT)
                + (port == -1 || port == 443 ? "" : ":" + port);
    }

    static boolean privateIpv4(String host) {
        if (host == null || !host.matches("(?:0|[1-9][0-9]{0,2})(?:\\.(?:0|[1-9][0-9]{0,2})){3}")) return false;
        String[] parts = host.split("\\.");
        int[] numbers = new int[4];
        for (int i=0;i<4;i++) {
            numbers[i]=Integer.parseInt(parts[i]);
            if (numbers[i]>255) return false;
        }
        return numbers[0]==10 || numbers[0]==172 && numbers[1]>=16 && numbers[1]<=31
                || numbers[0]==192 && numbers[1]==168;
    }

    static String discoveryHint(String raw, String resolved, int port) {
        if (raw == null || raw.length()>240 || !privateIpv4(resolved) || port<1 || port>65535) return null;
        try {
            URI url=invitation(raw);
            if (url.getRawFragment()!=null || (url.getPort()==-1?443:url.getPort())!=port) return null;
            String host=url.getHost().toLowerCase(Locale.ROOT);
            if (privateIpv4(host)) {
                if (!host.equals(resolved)) return null;
            } else if (!(host.endsWith(".local") || host.endsWith(".home.arpa"))) return null;
            return from(url);
        } catch (IllegalArgumentException ex) { return null; }
    }

    static URI health(URI invitation) {
        return URI.create(from(invitation) + "/api/health");
    }

    static URI invitation(String raw) {
        URI url = URI.create(raw.trim());
        String origin = from(url);
        String path = url.getRawPath();
        String fragment = url.getRawFragment();
        if ((!path.isEmpty() && !path.equals("/")) || url.getRawQuery() != null
                || (fragment != null && !fragment.matches("pair=[A-Za-z0-9_-]{43}"))) {
            throw new IllegalArgumentException();
        }
        return URI.create(origin + "/" + (fragment == null ? "" : "#" + fragment));
    }
}
