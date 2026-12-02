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
