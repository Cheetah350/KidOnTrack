package org.kidontrack.app;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.DecodeHintType;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.Collections;

/** Decode only the square visible to the family. No frame is written to storage. */
final class NativeQrFrame {
    private NativeQrFrame() {}

    static String decode(byte[] nv21, int width, int height) {
        if (width <= 0 || height <= 0 || nv21 == null || (long) width * height > nv21.length) return null;
        int side = Math.min(width, height);
        PlanarYUVLuminanceSource square = new PlanarYUVLuminanceSource(nv21, width, height,
                (width - side) / 2, (height - side) / 2, side, side, false);
        try {
            return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(square)),
                    Collections.singletonMap(DecodeHintType.TRY_HARDER, Boolean.TRUE)).getText();
        } catch (ReaderException | RuntimeException unreadable) {
            return null;
        }
    }
}
