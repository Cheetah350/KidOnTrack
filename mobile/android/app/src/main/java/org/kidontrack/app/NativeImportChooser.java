package org.kidontrack.app;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.widget.Toast;

/** One explicit, local document selection for the verified application page.
 * No general storage access, persistent grant, camera launch or arbitrary chooser intent. */
final class NativeImportChooser extends WebChromeClient {
    private final MainActivity host;
    private final String origin;
    private int request = -1;
    private ValueCallback<Uri[]> pending;
    private String page;

    NativeImportChooser(MainActivity host, String origin) {
        this.host = host;
        this.origin = origin;
    }

    private boolean active(WebView view) {
        if (!host.canImport(view, origin) || view.getUrl() == null) return false;
        NativeShellRoute route = NativeShellRoute.decide(origin, view.getUrl(), "GET", true);
        return route.kind == NativeShellRoute.Kind.SIGNED && "/".equals(route.asset);
    }

    @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                                FileChooserParams params) {
        if (pending != null || !active(view) || params.isCaptureEnabled()
                || params.getMode() != FileChooserParams.MODE_OPEN) return false;
        pending = callback;
        page = view.getUrl();
        try {
            request = host.allocateDocumentRequest();
            host.startActivityForResult(documentIntent(), request);
        } catch (RuntimeException unavailable) {
            finish(null);
            explainFailure();
        }
        return true;
    }

    static Intent documentIntent() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.putExtra(Intent.EXTRA_LOCAL_ONLY, true);
        intent.setType("*/*"); // CSV and ICS providers do not agree on MIME types.
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return intent;
    }

    static Uri selection(Intent data) {
        if (data == null || data.getClipData() != null
                || (data.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) == 0) return null;
        Uri uri = data.getData();
        return uri != null && "content".equals(uri.getScheme()) ? uri : null;
    }

    void result(WebView view, int code, int result, Intent data) {
        if (pending == null || request != code) return;
        Uri selected = null;
        if (result == Activity.RESULT_OK && active(view) && page.equals(view.getUrl())) {
            try {
                Uri uri = selection(data);
                if (uri != null && DocumentsContract.isDocumentUri(host, uri)
                        && host.checkUriPermission(uri, android.os.Process.myPid(), android.os.Process.myUid(),
                            Intent.FLAG_GRANT_READ_URI_PERMISSION) == PackageManager.PERMISSION_GRANTED) {
                    selected = uri;
                }
            } catch (RuntimeException invalid) { /* Refuse malformed provider responses. */ }
            if (selected == null) explainFailure();
        }
        finish(selected);
    }

    void cancel() {
        if (pending == null) return;
        host.finishActivity(request);
        finish(null);
    }

    private void finish(Uri selected) {
        ValueCallback<Uri[]> callback = pending;
        pending = null;
        page = null;
        request = -1;
        callback.onReceiveValue(selected == null ? null : new Uri[]{selected});
    }

    private void explainFailure() {
        String message;
        switch (host.getResources().getConfiguration().getLocales().get(0).getLanguage()) {
            case "fr": message = "Impossible d’ouvrir ce fichier. Choisis un document enregistré sur cet appareil."; break;
            case "nl": message = "Kan dit bestand niet openen. Kies een document op dit apparaat."; break;
            case "de": message = "Datei konnte nicht geöffnet werden. Wähle ein Dokument auf diesem Gerät."; break;
            default: message = "Could not open this file. Choose a document saved on this device.";
        }
        Toast.makeText(host, message, Toast.LENGTH_LONG).show();
    }
}
