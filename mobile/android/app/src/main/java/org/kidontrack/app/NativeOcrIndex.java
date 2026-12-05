package org.kidontrack.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** Optional assets are authorized only by an index read from the pinned shell. */
final class NativeOcrIndex {
    static final String INDEX = "/static/ocr-index.kot";
    static final String PREFIX = "/static/vendor/tesseract/";
    private static final int MAX_FILE = 8 * 1024 * 1024, MAX_TOTAL = 96 * 1024 * 1024;
    private static final Set<String> REQUIRED = new HashSet<>(Arrays.asList("tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
            "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
            "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
            "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
            "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt"));
    private NativeOcrIndex() {}
    interface Source { InputStream open(String relative) throws IOException; }
    private static final class Entry {
        final int size; final String digest;
        Entry(int size, String digest) { this.size = size; this.digest = digest; }
    }
    private static boolean allowed(String name) {
        return name.length() <= 256 && (REQUIRED.contains(name) || name.matches("core/tesseract-core(?:-[a-z0-9]+){1,4}\\.wasm(?:\\.js)?"));
    }
    private static IOException invalid() { return new IOException("Verified OCR resource unavailable"); }
    private static Map<String, Entry> parse(byte[] raw) throws IOException {
        if (raw == null || raw.length > 65536) throw invalid();
        for (byte b : raw) if (b != 10 && (b < 32 || b > 126)) throw invalid();
        String[] lines = new String(raw, StandardCharsets.US_ASCII).split("\n", -1);
        if (lines.length < 3 || !lines[0].equals("KOT-OCR-INDEX-1") || !lines[1].matches("0|[1-9][0-9]?") || !lines[lines.length-1].isEmpty()) throw invalid();
        int count = Integer.parseInt(lines[1]), total = 0;
        if (count > 64 || lines.length != count + 3) throw invalid();
        Map<String, Entry> entries = new HashMap<>();
        String previous = "";
        for (int i = 2; i < count + 2; i++) {
            String[] fields = lines[i].split(" ", -1);
            if (fields.length != 3 || !fields[0].matches("[1-9][0-9]{0,7}") || !fields[1].matches("[a-f0-9]{64}") || !allowed(fields[2]) || fields[2].compareTo(previous) <= 0) throw invalid();
            int size = Integer.parseInt(fields[0]);
            if (size > MAX_FILE || size > MAX_TOTAL-total) throw invalid();
            total += size; previous = fields[2]; entries.put(previous, new Entry(size, fields[1]));
        }
        if (count != 0 && !entries.keySet().containsAll(REQUIRED)) throw invalid();
        return entries;
    }
    static byte[] read(byte[] verifiedIndex, String target, Source source) throws IOException {
        if (target == null || !target.startsWith(PREFIX)) throw invalid();
        String name = target.substring(PREFIX.length());
        Entry entry = parse(verifiedIndex).get(name);
        if (entry == null || source == null) throw invalid();
        byte[] data = new byte[entry.size];
        try (InputStream in = source.open(name)) {
            if (in == null) throw invalid();
            int offset = 0;
            while (offset < data.length) {
                int n = in.read(data, offset, data.length-offset);
                if (n <= 0) throw invalid();
                offset += n;
            }
            if (in.read() != -1) throw invalid();
        }
        try {
            StringBuilder digest = new StringBuilder(64);
            for (byte b : MessageDigest.getInstance("SHA-256").digest(data)) digest.append(Character.forDigit((b & 255) >>> 4, 16)).append(Character.forDigit(b & 15, 16));
            if (!entry.digest.equals(digest.toString())) throw invalid();
        } catch (NoSuchAlgorithmException e) { throw new IOException(e); }
        return data;
    }
}
