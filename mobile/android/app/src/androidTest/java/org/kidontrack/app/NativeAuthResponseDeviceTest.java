package org.kidontrack.app;

import junit.framework.TestCase;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** Run on Android, where the actual strict platform JsonReader is available. */
public final class NativeAuthResponseDeviceTest extends TestCase {
    private static final String LOGIN="/api/login", JSON="application/json";
    private static final String VALID="{\"user\":{\"id\":3,\"role\":\"child\",\"name\":\"Example\",\"language\":\"fr\"},\"today\":\"2026-12-05\"}";
    private static byte[] bytes(String text) { return text.getBytes(StandardCharsets.UTF_8); }
    public void testCanonicalIdentity() throws Exception {
        byte[] canonical=NativeAuthResponse.canonical(LOGIN,200,JSON,bytes(VALID));
        assertEquals(3,new JSONObject(new String(canonical,StandardCharsets.UTF_8)).getJSONObject("user").getInt("id"));
    }
    public void testMalformedResponses() throws Exception {
        for(String raw:new String[]{"","{","[]","{}",VALID+"{}",VALID.replace("\"id\":3","\"id\":true"),
                VALID.replace("\"id\":3","\"id\":3,\"id\":4"),VALID.replace("\"id\":3","'id':3"),
                VALID.replace("\"id\":3","id:3"),VALID.replace("\"id\":3","\"id\":3.5")}) {
            try { NativeAuthResponse.canonical(LOGIN,200,JSON,bytes(raw)); fail("accepted malformed auth response"); }
            catch(Exception expected) { /* assertion errors are not caught */ }
        }
    }
}
