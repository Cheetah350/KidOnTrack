package org.kidontrack.app;

import android.util.JsonReader;
import android.util.JsonToken;
import java.io.IOException;
import java.io.StringReader;
import java.math.BigDecimal;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import org.json.JSONObject;

/** Parse strict bounded JSON, then return the same identity in canonical JSON.
 * Android's legacy JSONObject(String) parser accepts non-JSON syntax; do not
 * commit a cookie based on input the JavaScript parser might reject. */
final class NativeAuthResponse {
    private NativeAuthResponse() {}

    static byte[] canonical(String path, int status, String type, byte[] raw) throws Exception {
        if (raw.length < 1 || raw.length > NativeResponsePolicy.MAX_AUTH) throw new IOException("Invalid authentication response");
        String text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(raw)).toString();
        Map<String, Object> body;
        try (JsonReader reader = new JsonReader(new StringReader(text))) {
            reader.setLenient(false);
            body = object(reader, 0);
            if (reader.peek() != JsonToken.END_DOCUMENT) throw new IOException("Trailing authentication data");
        }
        NativeResponsePolicy.auth(path, status, type, raw.length, body);
        byte[] verified = new JSONObject(body).toString().getBytes(StandardCharsets.UTF_8);
        if (verified.length > NativeResponsePolicy.MAX_AUTH) throw new IOException("Invalid authentication response");
        return verified;
    }

    // The current server contract has scalar fields and one nested user
    // object. Refuse duplicates, unexpected depth and arrays; avoid a generic
    // recursive parser or any dependency on non-platform libraries.
    private static Map<String, Object> object(JsonReader reader, int depth) throws IOException {
        if (depth > 1 || reader.peek() != JsonToken.BEGIN_OBJECT) throw new IOException("Invalid authentication object");
        Map<String, Object> result = new LinkedHashMap<>();
        reader.beginObject();
        while (reader.hasNext()) {
            String name = reader.nextName();
            if (result.size() >= 32 || result.containsKey(name)) throw new IOException("Invalid authentication field");
            Object value;
            switch (reader.peek()) {
                case BEGIN_OBJECT:
                    if (depth != 0 || !"user".equals(name)) throw new IOException("Invalid authentication object");
                    value = object(reader, depth + 1);
                    break;
                case STRING: value = reader.nextString(); break;
                case BOOLEAN: value = reader.nextBoolean(); break;
                case NUMBER:
                    String number = reader.nextString();
                    if (number.length() > 32) throw new IOException("Invalid authentication number");
                    value = new BigDecimal(number).longValueExact();
                    break;
                case NULL: reader.nextNull(); value = JSONObject.NULL; break;
                default: throw new IOException("Invalid authentication field");
            }
            result.put(name, value);
        }
        reader.endObject();
        return result;
    }
}
