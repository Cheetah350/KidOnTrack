package org.kidontrack.app;

import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import junit.framework.TestCase;

public final class NativeImportChooserDeviceTest extends TestCase {
    public void testOnlyOneLocalDocumentAndNoWriteGrant() {
        Intent request = NativeImportChooser.documentIntent();
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, request.getAction());
        assertTrue(request.hasCategory(Intent.CATEGORY_OPENABLE));
        assertTrue(request.getBooleanExtra(Intent.EXTRA_LOCAL_ONLY, false));
        assertFalse(request.getBooleanExtra(Intent.EXTRA_ALLOW_MULTIPLE, false));
        assertEquals(Intent.FLAG_GRANT_READ_URI_PERMISSION, request.getFlags());
    }

    public void testRejectMissingGrantUnexpectedSchemesAndMultipleFiles() {
        Uri uri = Uri.parse("content://example.invalid/document/fixture");
        assertNull(NativeImportChooser.selection(null));
        Intent result = new Intent().setData(uri);
        assertNull(NativeImportChooser.selection(result));
        result.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        assertEquals(uri, NativeImportChooser.selection(result));
        for (String invalid : new String[]{"file:///example", "https://example.invalid", "data:text/plain,test"}) {
            assertNull(NativeImportChooser.selection(result.setData(Uri.parse(invalid))));
        }
        result.setData(uri);
        result.setClipData(ClipData.newRawUri("test", uri));
        assertNull(NativeImportChooser.selection(result));
    }
}
