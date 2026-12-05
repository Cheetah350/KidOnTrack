package org.kidontrack.app;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.TreeSet;
import java.util.Set;

public final class NativeOcrIndexContracts {
    static final String HASH = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824";
    static final String TARGET = NativeOcrIndex.PREFIX + "worker.min.js";
    static byte[] bytes(String s) { return s.getBytes(StandardCharsets.US_ASCII); }
    static String fixture() {
        var names = new TreeSet<>(Set.of("tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
            "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
            "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
            "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
            "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt"));
        StringBuilder text = new StringBuilder("KOT-OCR-INDEX-1\n" + names.size() + "\n");
        for (String name : names) text.append("5 ").append(HASH).append(' ').append(name).append('\n');
        return text.toString();
    }
    static void reject(String index, String target, String data) throws Exception {
        try { NativeOcrIndex.read(bytes(index), target, p -> new ByteArrayInputStream(bytes(data))); }
        catch (IOException expected) { return; }
        throw new AssertionError("accepted invalid OCR resource");
    }
    public static void main(String[] args) throws Exception {
        String index = fixture();
        byte[] result = NativeOcrIndex.read(bytes(index), TARGET, p -> new ByteArrayInputStream(bytes("hello")));
        if (!new String(result, StandardCharsets.US_ASCII).equals("hello")) throw new AssertionError();
        reject(index, TARGET, "jello"); reject(index, TARGET, "hell"); reject(index, TARGET, "helloo");
        reject(index, TARGET+"?v=1", "hello"); reject(index, NativeOcrIndex.PREFIX+"../worker.min.js", "hello");
        reject(index, "/static/worker.min.js", "hello"); reject(index, NativeOcrIndex.PREFIX+"unknown.js", "hello");
        reject("KOT-OCR-INDEX-1\n0\n", TARGET, "hello");
        reject(index.replace("worker.min.js\n", "unknown.js\n"), TARGET, "hello");
        reject(index.replace("5 ", "05 "), TARGET, "hello"); reject(index.replace("5 ", "8388609 "), TARGET, "hello");
        reject(index.replace("5 ", "8388608 "), TARGET, "hello");
        reject(index.replace("\n", "\r\n"), TARGET, "hello"); reject(index + "\n", TARGET, "hello");
        reject(index.replace("\n18\n", "\n17\n"), TARGET, "hello");
        reject(index.replace("tesseract.min.js\n", "worker.min.js\n"), TARGET, "hello");
        System.out.println("17 OCR index/verified byte contracts PASS");
    }
}
