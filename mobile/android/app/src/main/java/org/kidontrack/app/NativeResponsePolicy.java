package org.kidontrack.app;

import java.util.Locale;
import java.util.Map;

/** Validate bridge response admission before a session cookie can be committed. */
final class NativeResponsePolicy {
    private NativeResponsePolicy() {}
    static String type(String method, int status, String type, int bytes, int maxBytes) {
        String value = type == null ? "application/octet-stream" : type;
        if (status < 200 || status > 599 || status >= 300 && status < 400 ||
            bytes < 0 || bytes > maxBytes ||
            ("HEAD".equals(method) || status == 204 || status == 205) && bytes != 0 ||
            value.length() > 256 || !value.matches("[ -~]+")) {
            throw new IllegalArgumentException("Native response rejected");
        }
        return value;
    }

    static final int MAX_AUTH = 128 * 1024;
    static void auth(String path, int status, String type, int bytes, Map<String, Object> body) {
        if (!("/api/login".equals(path) || "/api/pairing/redeem".equals(path)) || status != 200 ||
            type == null || !"application/json".equals(type.split(";", -1)[0].trim().toLowerCase(Locale.ROOT)) ||
            bytes < 1 || bytes > MAX_AUTH || body == null || !(body.get("user") instanceof Map)) {
            throw new IllegalArgumentException("Invalid authentication response");
        }
        Map<?, ?> user = (Map<?, ?>) body.get("user");
        Object id = user.get("id"), role = user.get("role"), name = user.get("name"), language = user.get("language");
        Object scoped = user.get("scoped"), paired = body.get("paired"), today = body.get("today");
        if (!(id instanceof Integer || id instanceof Long) ||
            ((Number) id).longValue() < 1 || ((Number) id).longValue() > 9_007_199_254_740_991L ||
            !("child".equals(role) || "parent".equals(role)) ||
            !(name instanceof String) || ((String) name).isEmpty() ||
            !(language instanceof String) || !((String) language).matches("[a-z]{2}") ||
            !(today instanceof String) || !((String) today).matches("[0-9]{4}-[0-9]{2}-[0-9]{2}") ||
            user.containsKey("scoped") && !(scoped instanceof Boolean) ||
            Boolean.TRUE.equals(scoped) && !"parent".equals(role) ||
            body.containsKey("paired") && !(paired instanceof Boolean) ||
            ("/api/pairing/redeem".equals(path)
                ? !Boolean.TRUE.equals(paired) || Boolean.TRUE.equals(scoped)
                : Boolean.TRUE.equals(paired))) {
            throw new IllegalArgumentException("Invalid authentication identity");
        }
    }
}
