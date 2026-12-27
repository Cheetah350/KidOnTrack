package org.kidontrack.app;

import static org.junit.Assert.*;
import com.google.zxing.BarcodeFormat;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.qrcode.QRCodeWriter;
import java.util.Arrays;
import org.junit.Test;

public class NativeQrFrameTest {
    @Test public void decodesDensePreviewAtAnyCameraAngle() throws Exception {
        String payload = "KOT1|https://192.168.1.12:8443|" + "Ab3+/Cz2".repeat(90) + "|" + "_".repeat(43);
        int width = 1280, height = 720;
        BitMatrix qr = new QRCodeWriter().encode(payload, BarcodeFormat.QR_CODE, height, height);
        byte[] frame = new byte[width * height * 3 / 2];
        for (int angle = 0; angle < 360; angle += 90) {
            Arrays.fill(frame, (byte) 235);
            for (int y = 0; y < height; y++) {
                for (int x = 0; x < height; x++) {
                    if (qr.get(x, y)) frame[y * width + (width - height) / 2 + x] = 16;
                }
            }
            assertEquals(payload, NativeQrFrame.decode(frame, width, height));
            qr.rotate90();
        }
    }

    @Test public void rejectsBlankOrIncompleteFrames() {
        assertNull(NativeQrFrame.decode(null, 640, 480));
        assertNull(NativeQrFrame.decode(new byte[64], 640, 480));
        assertNull(NativeQrFrame.decode(new byte[640 * 480], 640, 480));
    }
}
