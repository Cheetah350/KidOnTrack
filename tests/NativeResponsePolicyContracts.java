package org.kidontrack.app;

public class NativeResponsePolicyContracts {
    static final int MAX = 16 * 1024 * 1024;
    static int checks;
    static String type(String method, int status, String type, int bytes) {
        return NativeResponsePolicy.type(method, status, type, bytes, MAX);
    }
    static void accept(String method, int status, String type, int bytes, String expected) {
        if (!expected.equals(type(method, status, type, bytes))) throw new AssertionError();
        checks++;
    }
    static void reject(String method, int status, String type, int bytes) {
        try { type(method, status, type, bytes); throw new AssertionError("accepted invalid response"); }
        catch (IllegalArgumentException expected) { checks++; }
    }
    public static void main(String[] args) {
        accept("GET", 200, null, 1, "application/octet-stream");
        accept("GET", 200, "application/json", MAX, "application/json");
        accept("HEAD", 200, "text/plain", 0, "text/plain");
        accept("GET", 204, null, 0, "application/octet-stream");
        accept("POST", 205, null, 0, "application/octet-stream");
        accept("GET", 400, "a".repeat(256), 1, "a".repeat(256));
        reject("GET", 199, null, 0); reject("GET", 302, null, 0); reject("GET", 600, null, 0);
        reject("GET", 200, null, -1); reject("GET", 200, null, MAX+1);
        reject("HEAD", 200, null, 1); reject("GET", 204, null, 1); reject("POST", 205, null, 1);
        reject("GET", 200, "", 0); reject("GET", 200, "text/é", 0); reject("GET", 200, "a\n", 0);
        reject("GET", 200, "a".repeat(257), 0);
        System.out.println("Android native response admission: " + checks + " contracts PASS");
    }
}
