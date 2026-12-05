package org.kidontrack.app;

import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Locale;
import java.util.function.BooleanSupplier;

/** Fixed-buffer backup admission and transfer; no UI or network dependency. */
final class NativeBackupFile {
    static final int BUFFER = 64 * 1024;
    static final long RESERVE = 16L * 1024 * 1024;
    private static final byte[] MAGIC = "SQLite format 3\0".getBytes(StandardCharsets.US_ASCII);
    private NativeBackupFile() {}

    static long length(int status, String type, String declared, String encoding,
                       boolean hasCookie, long available) throws IOException {
        if (status != 200 || type == null || !"application/octet-stream".equals(type.trim().toLowerCase(Locale.ROOT)) ||
            declared == null || !declared.matches("[1-9][0-9]{0,18}") ||
            encoding != null && !"identity".equalsIgnoreCase(encoding.trim()) || hasCookie)
            throw new IOException("Invalid backup response");
        final long size;
        try { size = Long.parseLong(declared); }
        catch (NumberFormatException e) { throw new IOException("Invalid backup size", e); }
        if (size < 512 || size % 512 != 0 || available < RESERVE || size > available - RESERVE)
            throw new IOException("Insufficient space or invalid backup size");
        return size;
    }

    private static long unsigned32(byte[] h, int i) {
        return ((long)(h[i]&255)<<24)|((long)(h[i+1]&255)<<16)|((long)(h[i+2]&255)<<8)|(h[i+3]&255);
    }
    static void validateHeader(byte[] h, long size) throws IOException {
        if (h.length != 100 || !Arrays.equals(Arrays.copyOf(h, 16), MAGIC)) throw new IOException("Not SQLite");
        int page = ((h[16]&255)<<8)|(h[17]&255);
        if (page == 1) page = 65536;
        if (page < 512 || page > 65536 || (page & (page - 1)) != 0 || size < page || size % page != 0)
            throw new IOException("Invalid SQLite page size");
        long pages = unsigned32(h, 28);
        if (pages != 0 && unsigned32(h, 24) == unsigned32(h, 92) && pages != size / page)
            throw new IOException("Invalid SQLite page count");
    }

    static void copy(InputStream in, OutputStream out, long expected, BooleanSupplier current) throws IOException {
        byte[] header = new byte[100];
        int pos = 0;
        while (pos < header.length) {
            if (!current.getAsBoolean()) throw new IOException("Backup cancelled");
            int n = in.read(header, pos, header.length-pos);
            if (n <= 0) throw new EOFException("Incomplete backup");
            pos += n;
        }
        validateHeader(header, expected);
        if (!current.getAsBoolean()) throw new IOException("Backup cancelled");
        out.write(header);
        byte[] buffer = new byte[BUFFER];
        long left = expected-header.length;
        while (left > 0) {
            if (!current.getAsBoolean()) throw new IOException("Backup cancelled");
            int n = in.read(buffer, 0, (int)Math.min(buffer.length,left));
            if (n <= 0) throw new EOFException("Incomplete backup");
            if (!current.getAsBoolean()) throw new IOException("Backup cancelled");
            out.write(buffer,0,n);left-=n;
        }
        if (!current.getAsBoolean() || in.read()!=-1) throw new IOException("Cancelled or excess backup bytes");
        out.flush();
    }
}
