package org.kidontrack.app;

import android.Manifest;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ServiceWorkerController;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerWebSettings;
import android.webkit.WebResourceError;
import android.webkit.WebResourceResponse;
import android.webkit.SslErrorHandler;
import android.net.http.SslError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import androidx.webkit.WebStorageCompat;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import java.net.URI;
import java.net.Proxy;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;
import java.util.Collections;
import org.json.JSONException;
import org.json.JSONObject;

/** A client for one explicitly configured HTTPS origin. */
public class MainActivity extends Activity {
    private static final int REQUEST_NOTIFICATIONS = 11;
    private WebView web;
    private String origin;
    private SharedPreferences prefs;
    private LinearLayout retryPanel;
    private TextView retryMessage;
    private enum Verification { OK, TLS_ERROR, UNAVAILABLE }
    private boolean failed;
    private boolean rendererLost;
    private boolean tlsFailed;
    private boolean shellOpening;
    private NativeProfileMigration migration;
    private LanDiscovery discovery;
    private AlertDialog discoveryDialog;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = NativeState.prefs(this);
        origin = prefs.getString("origin", null);
        if (!prepareNativeProfile()) return;
        if (prefs.getBoolean("erasing", false)) forgetServer();
        else if (origin == null) configure();
        else open(origin + "/");
    }

    private LinearLayout layout(int paddingDp) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int padding = Math.round(paddingDp * getResources().getDisplayMetrics().density);
        root.setPadding(padding, padding, padding, padding);
        if (Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(padding + bars.left, padding + bars.top, padding + bars.right,
                        padding + bars.bottom);
                return insets;
            });
        }
        return root;
    }

    private void configure() {
        LinearLayout root = layout(16);
        TextView title = new TextView(this);
        title.setText(R.string.app_name);
        title.setTextSize(24);
        root.addView(title);

        EditText url = new EditText(this);
        url.setSingleLine(true);
        url.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI
                | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        url.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        url.setSaveEnabled(false);
        url.setHint(R.string.invitation);
        root.addView(url);

        Button connect = new Button(this);
        connect.setText(R.string.connect);
        connect.setOnClickListener(view -> {
            try {
                URI invitation = PrivateOrigin.invitation(url.getText().toString());
                String candidate = PrivateOrigin.from(invitation);
                connect.setEnabled(false);
                url.setEnabled(false);
                new Thread(() -> {
                    Verification verified = verifyServer(invitation);
                    runOnUiThread(() -> {
                        if (isFinishing() || isDestroyed() || origin != null || prefs.getBoolean("erasing", false)) return;
                        if (verified != Verification.OK || !prefs.edit().putString("origin", candidate).commit()) {
                            connect.setEnabled(true);
                            url.setEnabled(true);
                            url.setError(verified == Verification.TLS_ERROR ? tlsNotice() : connectionNotice());
                            return;
                        }
                        origin = candidate;
                        url.setText("");
                        open(invitation.toString());
                    });
                }, "kot-association-check").start();
            } catch (IllegalArgumentException ex) {
                url.setError(getString(R.string.bad_invitation));
            }
        });
        root.addView(connect);
        Button find = new Button(this);
        find.setText(discoveryText(0));
        find.setOnClickListener(v -> {
            if (origin != null || !connect.isEnabled()) return;
            if(discovery!=null)discovery.cancel();
            LanDiscovery scan=new LanDiscovery(this);
            discovery=scan;
            AlertDialog progress=new AlertDialog.Builder(this).setMessage(discoveryText(1))
                .setNegativeButton(android.R.string.cancel,(d,w)->scan.cancel()).create();
            progress.setOnCancelListener(d->scan.cancel());
            discoveryDialog=progress;
            progress.show();
            scan.start(hints->{
                if(discovery!=scan||isFinishing()||isDestroyed()||origin!=null)return;
                discovery=null;
                discoveryDialog=null;
                progress.dismiss();
                if(hints.isEmpty()){
                    new AlertDialog.Builder(this).setMessage(discoveryText(2))
                        .setPositiveButton(android.R.string.ok,null).show();
                    return;
                }
                String[] choices=hints.toArray(new String[0]);
                new AlertDialog.Builder(this).setTitle(discoveryText(3)).setItems(choices,(d,w)->{
                    if(origin==null&&connect.isEnabled())url.setText(choices[w]);
                }).setNegativeButton(android.R.string.cancel,null).show();
            });
        });
        root.addView(find);
        setContentView(root);
    }

    private String discoveryText(int index) {
        String language=getResources().getConfiguration().getLocales().get(0).getLanguage();
        String[] values;
        switch(language){
            case "fr": values=new String[]{"Rechercher un serveur local","Recherche de serveurs…","Aucun serveur détecté. Utilise son adresse ou son lien d’invitation.","Sélectionner une adresse non vérifiée"};break;
            case "nl": values=new String[]{"Lokale server zoeken","Servers zoeken…","Geen server gevonden. Gebruik het adres of de uitnodigingslink.","Kies een niet-geverifieerd adres"};break;
            case "de": values=new String[]{"Lokalen Server suchen","Server werden gesucht…","Kein Server gefunden. Verwende die Adresse oder den Einladungslink.","Nicht verifizierte Adresse auswählen"};break;
            default: values=new String[]{"Find local server","Searching for servers…","No server found. Use its address or invitation link.","Select an unverified address"};
        }
        return values[index];
    }

    @Override protected void onStop(){
        if(discovery!=null){discovery.cancel();discovery=null;}
        if(discoveryDialog!=null){discoveryDialog.dismiss();discoveryDialog=null;}
        super.onStop();
    }

    private static Verification verifyServer(URI invitation) {
        HttpsURLConnection connection = null;
        try {
            // Do not send the invitation fragment or WebView cookies.
            // Retain platform hostname and certificate-chain validation.
            URI health = PrivateOrigin.health(invitation);
            connection = (HttpsURLConnection) health.toURL().openConnection(Proxy.NO_PROXY);
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(5000);
            connection.setReadTimeout(5000);
            connection.setUseCaches(false);
            connection.setRequestProperty("Accept", "application/json");
            if (connection.getResponseCode() != 200) return Verification.UNAVAILABLE;
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            try (InputStream stream = connection.getInputStream()) {
                byte[] buffer = new byte[512];
                long deadline = android.os.SystemClock.elapsedRealtime() + 5000;
                for (int n; (n = stream.read(buffer)) != -1;) {
                    if (data.size() + n > 4096 || android.os.SystemClock.elapsedRealtime() > deadline) return Verification.UNAVAILABLE;
                    data.write(buffer, 0, n);
                }
            }
            JSONObject value = new JSONObject(new String(data.toByteArray(), StandardCharsets.UTF_8));
            return "KidOnTrack".equals(value.optString("application")) && "ok".equals(value.optString("status"))
                    ? Verification.OK : Verification.UNAVAILABLE;
        } catch (SSLException ignored) {
            return Verification.TLS_ERROR;
        } catch (Exception ignored) {
            return Verification.UNAVAILABLE;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private boolean matchesOrigin(String url) {
        try {
            return origin != null && origin.equals(PrivateOrigin.from(URI.create(url)));
        } catch (IllegalArgumentException ex) {
            return false;
        }
    }

    private boolean prepareNativeProfile() {
        boolean signed=BuildConfig.KOT_SIGNED_SHELL, previous=prefs.getBoolean("native_shell_profile",false);
        if(signed==previous)return true;
        // Never allow an older service worker to control a signed shell, or
        // silently switch a verified profile back to legacy network loading.
        if(previous||prefs.getBoolean("erasing",false)){
            showShellFailure(true);return false;
        }
        if(origin!=null){
            migrateProfile();
            return false;
        }
        if(new java.io.File(getApplicationInfo().dataDir,"app_webview").exists()){
            showShellFailure(true);return false;
        }
        if(!prefs.edit().putBoolean("native_shell_profile",true).commit()){showShellFailure(true);return false;}
        return true;
    }

    private void migrateProfile(){
        if(shellOpening||migration!=null)return;
        if(!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)||
                !WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)){showShellFailure(true);return;}
        shellOpening=true;final String expectedOrigin=origin;
        TextView loading=new TextView(this);loading.setText(R.string.app_name);setContentView(loading);
        new Thread(()->{
            boolean verified;
            try{NativeShellWeb.load(this);verified=true;}catch(Exception rejected){verified=false;}
            final boolean ready=verified;
            runOnUiThread(()->{
                shellOpening=false;
                if(isFinishing()||isDestroyed()||!java.util.Objects.equals(expectedOrigin,origin)||prefs.getBoolean("erasing",false))return;
                if(!ready){showShellFailure(true);return;}
                migration=new NativeProfileMigration(this,expectedOrigin,success->{
                    migration=null;
                    if(isFinishing()||isDestroyed())return;
                    if(!success||!prefs.edit().putBoolean("native_shell_profile",true).commit()){showShellFailure(true);return;}
                    open(expectedOrigin+"/");
                });
                migration.start();
            });
        },"kot-profile-migration").start();
    }

    private void showShellFailure(boolean profileMismatch) {
        LinearLayout root=layout(16);
        TextView message=new TextView(this);
        String language=getResources().getConfiguration().getLocales().get(0).getLanguage();
        switch(language){
            case "fr": message.setText(profileMismatch?"Profil existant conservé. Migration du profil requise avant d’ouvrir cette version.":"Interface signée indisponible. Réessaie sans effacer les données.");break;
            case "nl": message.setText(profileMismatch?"Bestaand profiel behouden. Profielmigratie vereist voordat deze versie kan worden geopend.":"Ondertekende interface niet beschikbaar. Probeer opnieuw zonder gegevens te wissen.");break;
            case "de": message.setText(profileMismatch?"Vorhandenes Profil bleibt erhalten. Vor dem Öffnen dieser Version ist eine Profilmigration erforderlich.":"Signierte Oberfläche nicht verfügbar. Erneut versuchen, ohne Daten zu löschen.");break;
            default: message.setText(profileMismatch?"Existing profile retained. Profile migration is required before opening this version.":"Signed interface unavailable. Retry without clearing data.");break;
        }
        root.addView(message);
        if(profileMismatch&&BuildConfig.KOT_SIGNED_SHELL&&!prefs.getBoolean("native_shell_profile",false)&&origin!=null&&!prefs.getBoolean("erasing",false)){
            Button retry=new Button(this);retry.setText(R.string.connect);retry.setOnClickListener(v->migrateProfile());root.addView(retry);
        }
        if(!profileMismatch&&origin!=null){
            Button retry=new Button(this);retry.setText(R.string.connect);retry.setOnClickListener(v->open(origin+"/"));root.addView(retry);
            Button settings=new Button(this);settings.setText(R.string.device_settings);settings.setOnClickListener(v->showDeviceSettings());root.addView(settings);
        }
        setContentView(root);
    }

    private void open(String url) {
        if(!BuildConfig.KOT_SIGNED_SHELL){openWeb(url,null);return;}
        if(shellOpening)return;
        if(!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)){showShellFailure(false);return;}
        shellOpening=true;
        final String expectedOrigin=origin;
        TextView loading=new TextView(this);loading.setText(R.string.app_name);setContentView(loading);
        new Thread(()->{
            VerifiedShellStore.LoadedShell verified=null;
            try{verified=NativeShellWeb.load(this);}catch(Exception rejected){/* fail closed */}
            final VerifiedShellStore.LoadedShell shell=verified;
            runOnUiThread(()->{
                shellOpening=false;
                if(isFinishing()||isDestroyed()||prefs.getBoolean("erasing",false)||!java.util.Objects.equals(expectedOrigin,origin))return;
                if(shell==null){showShellFailure(false);return;}
                try{openWeb(url,shell);}catch(RuntimeException rejected){closeWebView();showShellFailure(false);}
            });
        },"kot-verified-shell").start();
    }

    private void openWeb(String url, VerifiedShellStore.LoadedShell shell) {
        final String shellOrigin=origin;
        web = new WebView(this);
        failed = false;
        rendererLost = false;
        tlsFailed = false;
        ServiceWorkerWebSettings worker = ServiceWorkerController.getInstance().getServiceWorkerWebSettings();
        worker.setAllowFileAccess(false);
        worker.setAllowContentAccess(false);
        worker.setCacheMode(WebSettings.LOAD_DEFAULT);
        worker.setBlockNetworkLoads(shell!=null);
        if(shell!=null)ServiceWorkerController.getInstance().setServiceWorkerClient(new ServiceWorkerClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebResourceRequest request){return NativeShellWeb.denied();}
        });
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);
        settings.setCacheMode(shell==null?WebSettings.LOAD_DEFAULT:WebSettings.LOAD_NO_CACHE);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);

        if(shell!=null)WebViewCompat.addDocumentStartJavaScript(web,"Object.defineProperty(window,'__kotNativeVerifiedShell',{value:true});",Collections.singleton(shellOrigin));
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest request){
                return shell==null?null:NativeShellWeb.intercept(shellOrigin,shell,request);
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if(shell!=null&&request.isForMainFrame())return NativeShellRoute.decide(shellOrigin,request.getUrl().toString(),request.getMethod(),true).kind!=NativeShellRoute.Kind.SIGNED;
                return !matchesOrigin(request.getUrl().toString());
            }

            @Override public void onPageStarted(WebView view, String url, Bitmap favicon) {
                if (view != web) return;
                if (!matchesOrigin(url)||(shell!=null&&NativeShellRoute.decide(shellOrigin,url,"GET",true).kind!=NativeShellRoute.Kind.SIGNED)) { view.stopLoading(); return; }
                showFailure(false);
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (view == web && request.isForMainFrame()) {
                    showFailure(true);
                    if (error.getErrorCode() == WebViewClient.ERROR_FAILED_SSL_HANDSHAKE) {
                        tlsFailed = true;
                        if (retryMessage != null) retryMessage.setText(tlsNotice());
                    }
                }
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse error) {
                if (view == web && request.isForMainFrame() && error.getStatusCode() >= 400) showFailure(true);
            }
            @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                // A gone renderer cannot be reused. Keep persistent storage
                // and never replay a one-use invitation or clear the profile.
                boolean current = view == web;
                if (current) web = null;
                if (view.getParent() instanceof LinearLayout) ((LinearLayout) view.getParent()).removeView(view);
                view.destroy();
                if (current) {
                    rendererLost = true;
                    showFailure(true);
                    if (retryMessage != null) retryMessage.setText(rendererNotice());
                }
                return true;
            }
            @Override public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.cancel();
                if (view == web) {
                    showFailure(true);
                    tlsFailed = true;
                    if (retryMessage != null) retryMessage.setText(tlsNotice());
                }
            }
        });
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(web, "KotNative", Collections.singleton(origin),
                    (view, message, source, isMain, reply) -> {
                        if (view == web && !prefs.getBoolean("erasing", false) && isMain && matchesOrigin(source.toString())) receive(message.getData());
                    });
        }

        LinearLayout root = layout(0);
        Button deviceSettings = new Button(this);
        deviceSettings.setText(R.string.device_settings);
        deviceSettings.setOnClickListener(view -> showDeviceSettings());
        root.addView(deviceSettings);
        retryPanel = new LinearLayout(this);
        retryPanel.setOrientation(LinearLayout.VERTICAL);
        retryMessage = new TextView(this);
        retryMessage.setText(connectionNotice());
        retryPanel.addView(retryMessage);
        Button retry = new Button(this);
        retry.setText(R.string.connect);
        retry.setOnClickListener(v -> retryConnection());
        retryPanel.addView(retry);
        retryPanel.setVisibility(View.GONE);
        root.addView(retryPanel);
        root.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        web.loadUrl(url);
    }

    private String connectionNotice() {
        String language = getResources().getConfiguration().getLocales().get(0).getLanguage();
        switch (language) {
            case "fr": return "Connexion indisponible. Réessaie avec ton serveur de confiance.";
            case "nl": return "Verbinding niet beschikbaar. Probeer opnieuw met je vertrouwde server.";
            case "de": return "Keine Verbindung. Versuche es erneut mit deinem vertrauenswürdigen Server.";
            default: return "Connection unavailable. Retry with your trusted server.";
        }
    }

    private String rendererNotice() {
        switch (getResources().getConfiguration().getLocales().get(0).getLanguage()) {
            case "fr": return "L’interface s’est arrêtée. Réessaie sans effacer les données locales.";
            case "nl": return "De interface is gestopt. Probeer opnieuw zonder lokale gegevens te wissen.";
            case "de": return "Die Oberfläche wurde beendet. Versuche es erneut, ohne lokale Daten zu löschen.";
            default: return "The interface stopped. Retry without clearing local data.";
        }
    }

    private String tlsNotice() {
        switch (getResources().getConfiguration().getLocales().get(0).getLanguage()) {
            case "fr": return "Certificat HTTPS non vérifié. Demande à un parent de vérifier le nom du serveur et sa confiance TLS.";
            case "nl": return "HTTPS-certificaat niet geverifieerd. Vraag een ouder de servernaam en TLS-vertrouwen te controleren.";
            case "de": return "HTTPS-Zertifikat nicht verifiziert. Bitte einen Elternteil, Servername und TLS-Vertrauen zu prüfen.";
            default: return "HTTPS certificate not verified. Ask a parent to check the server name and TLS trust.";
        }
    }

    private void showFailure(boolean value) {
        failed = value;
        tlsFailed = false;
        if (retryMessage != null) retryMessage.setText(connectionNotice());
        if (retryPanel != null) retryPanel.setVisibility(value ? View.VISIBLE : View.GONE);
    }

    private void retryConnection() {
        if (origin == null || prefs.getBoolean("erasing", false) || isFinishing() || isDestroyed()) return;
        // Never replay an invitation fragment or change the trusted origin.
        if (web == null) {
            if (rendererLost) open(origin + "/");
            return;
        }
        showFailure(false);
        web.loadUrl(origin + "/");
    }

    @Override protected void onResume() {
        super.onResume();
        if (origin != null && !prefs.getBoolean("erasing", false)) NativeState.refreshAfterResume(this);
        // A crashing renderer requires an explicit retry, not a crash loop.
        if (failed && !rendererLost && !tlsFailed) retryConnection();
    }

    private void receive(String data) {
        if (data == null || data.length() > 256) return;
        try {
            JSONObject message = new JSONObject(data);
            if ("clear".equals(message.optString("type"))) {
                NativeState.clear(this);
                return;
            }
            if (!"snapshot".equals(message.optString("type"))) return;
            long now = System.currentTimeMillis();
            if (!message.has("valid_until")) {
                NativeState.clear(this); // Older shell has no household-day boundary.
                return;
            }
            DaySnapshot snapshot = DaySnapshot.read(integer(message, "done"),
                    integer(message, "total"), integer(message, "next"), now, integer(message, "valid_until"), now);
            if (snapshot != null) NativeState.save(this, snapshot, message.optString("language"));
            else NativeState.clear(this);
        } catch (JSONException ignored) {
            // Invalid bridge messages do not modify native state.
        }
    }

    private static long integer(JSONObject message, String key) throws JSONException {
        Object value = message.get(key);
        if (value instanceof Integer || value instanceof Long) return ((Number) value).longValue();
        throw new JSONException(key);
    }

    private void showDeviceSettings() {
        boolean enabled = NativeState.remindersEnabled(this);
        String[] items = {getString(enabled ? R.string.disable_reminders : R.string.enable_reminders),
                getString(R.string.forget_server)};
        new AlertDialog.Builder(this).setItems(items, (dialog, selected) -> {
            if (selected == 0) setReminders(!enabled);
            else new AlertDialog.Builder(this).setMessage(R.string.confirm_forget)
                    .setPositiveButton(R.string.erase, (confirm, which) -> forgetServer())
                    .setNegativeButton(android.R.string.cancel, null).show();
        }).show();
    }

    private void setReminders(boolean enabled) {
        if (enabled && !ReminderReceiver.canPost(this)) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQUEST_NOTIFICATIONS);
        } else {
            NativeState.setReminders(this, enabled);
        }
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        if (code == REQUEST_NOTIFICATIONS) NativeState.setReminders(this, ReminderReceiver.canPost(this));
    }

    private void forgetServer() {
        if (!prefs.edit().putBoolean("erasing", true).commit()) {
            closeWebView();
            NativeState.clear(this);
            TextView failure = new TextView(this);
            failure.setText(R.string.erase_failed);
            setContentView(failure);
            return;
        }
        NativeState.clear(this);
        TextView status = new TextView(this);
        status.setText(R.string.erasing);
        setContentView(status);
        closeWebView();

        if (WebViewFeature.isFeatureSupported(WebViewFeature.DELETE_BROWSING_DATA)) {
            WebStorageCompat.deleteBrowsingData(WebStorage.getInstance(), () -> {
                CookieManager.getInstance().flush();
                if (!prefs.edit().clear().putBoolean("native_shell_profile",BuildConfig.KOT_SIGNED_SHELL).commit()) {
                    status.setText(R.string.erase_failed);
                    return;
                }
                origin = null;
                if (!isFinishing() && !isDestroyed()) configure();
            });
        } else if (!getSystemService(ActivityManager.class).clearApplicationUserData()) {
            status.setText(R.string.erase_failed);
        }
    }

    private void closeWebView() {
        if (web != null) {
            WebView closing = web;
            web = null;
            closing.stopLoading();
            if (closing.getParent() instanceof LinearLayout) ((LinearLayout) closing.getParent()).removeView(closing);
            closing.destroy();
        }
        retryPanel = null;
        retryMessage = null;
        failed = false;
        rendererLost = false;
        tlsFailed = false;
    }

    @Override protected void onPause() {
        super.onPause();
        if (web != null) CookieManager.getInstance().flush();
    }

    @Override protected void onDestroy() {
        if(migration!=null){migration.cancel();migration=null;}
        closeWebView();
        super.onDestroy();
    }
}
