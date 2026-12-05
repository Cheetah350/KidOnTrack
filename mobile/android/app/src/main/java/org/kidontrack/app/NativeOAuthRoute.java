package org.kidontrack.app;

import java.net.URI;
import java.net.URLDecoder;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.HashSet;
import java.util.Arrays;

/** Only an exact provider authorization request may leave the signed renderer. */
final class NativeOAuthRoute {
    private NativeOAuthRoute() {}
    static boolean allows(String origin, String address) {
        try {
            if (address == null || address.length() > 8192) return false;
            URI uri = URI.create(address);
            if (!"https".equals(uri.getScheme()) || uri.getRawUserInfo() != null || uri.getPort() != -1
                    || uri.getRawFragment() != null || uri.getRawQuery() == null) return false;
            boolean google = "accounts.google.com".equals(uri.getHost()) && "/o/oauth2/v2/auth".equals(uri.getRawPath());
            boolean outlook = "login.microsoftonline.com".equals(uri.getHost()) && "/common/oauth2/v2.0/authorize".equals(uri.getRawPath());
            if (!google && !outlook) return false;
            Map<String, String> fields = new HashMap<>();
            for (String part : uri.getRawQuery().split("&", -1)) {
                int sep = part.indexOf('=');
                if (sep <= 0) return false;
                String key = part.substring(0, sep), value = URLDecoder.decode(part.substring(sep + 1), "UTF-8");
                if (value.isEmpty() || value.length() > 4096 || value.chars().anyMatch(c -> c < 32 || c > 126)
                        || fields.putIfAbsent(key, value) != null) return false;
            }
            Set<String> common = new HashSet<>(Arrays.asList("client_id", "response_type", "redirect_uri", "scope", "state", "code_challenge", "code_challenge_method", "prompt", google ? "access_type" : "response_mode"));
            return fields.keySet().equals(common) && "code".equals(fields.get("response_type"))
                    && (origin + "/calendar-oauth").equals(fields.get("redirect_uri"))
                    && fields.get("state").matches("n_[A-Za-z0-9_-]{43}")
                    && fields.get("code_challenge").matches("[A-Za-z0-9_-]{43}")
                    && "S256".equals(fields.get("code_challenge_method"))
                    && (google ? "offline".equals(fields.get("access_type")) && "consent".equals(fields.get("prompt"))
                               : "query".equals(fields.get("response_mode")) && "select_account".equals(fields.get("prompt")));
        } catch (Exception rejected) { return false; }
    }
}
