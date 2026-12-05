package org.kidontrack.app;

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
}
