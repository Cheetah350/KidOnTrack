package org.kidontrack.app;

import android.Manifest;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.pm.PackageManager;
import android.widget.ScrollView;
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
    private static final int REQUEST_NOTIFICATIONS = 11, REQUEST_CAMERA = 12;
    private NativeQrCamera camera;
    private AlertDialog qrDialog;
    private WebView web;
    private NativeImportChooser imports;
    private String origin;
    private SharedPreferences prefs;
    private LinearLayout retryPanel;
    private TextView retryMessage;
    private enum Verification { OK, TLS_ERROR, UNAVAILABLE }
    private boolean failed;
    private boolean rendererLost;
    private boolean tlsFailed;
    private boolean shellOpening;
    // Debug-only bounded categorical trace, accessible to the hosted synthetic
    // instrumentation even if no WebView exists. Never record URLs or values.
    private final StringBuilder enrollmentTrace=new StringBuilder();
    private synchronized void traceEnrollment(String stage){
        if(BuildConfig.DEBUG&&enrollmentTrace.length()<1024)
            enrollmentTrace.append(android.os.SystemClock.elapsedRealtime()).append(':').append(stage).append(';');
    }
    synchronized String enrollmentDiagnostics(){return BuildConfig.DEBUG?enrollmentTrace.toString():"";}
    private NativeProfileMigration migration;
    private NativePrivateTransport privateTransport;
    private NativeBackupExport backupExport;
    private int nextBackupRequest=4812;
    private LanDiscovery discovery;
    private AlertDialog discoveryDialog;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if(state!=null)nextBackupRequest=Math.max(nextBackupRequest,state.getInt("nextBackupRequest",4812));
        NativeBackupExport.cleanupAfterRestart(this);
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

        Button connect = new Button(this);
        if (BuildConfig.KOT_SIGNED_SHELL) {
            TextView guidance = new TextView(this);
            guidance.setText(R.string.qr_help);
            guidance.setTextSize(16);
            int gap = Math.round(12 * getResources().getDisplayMetrics().density);
            guidance.setPadding(0, gap, 0, gap);
            root.addView(guidance);
            Button scan = new Button(this);
            scan.setId(R.id.scan_code);
            scan.setText(R.string.qr_scan);
            scan.setAllCaps(false);
            scan.setTextColor(android.graphics.Color.WHITE);
            scan.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff11685d));
            scan.setOnClickListener(v -> {
                if (!connect.isEnabled() || !canReadQr()) return;
                if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) startCamera();
                else requestPermissions(new String[]{Manifest.permission.CAMERA}, REQUEST_CAMERA);
            });
            root.addView(scan);
            Button paste = new Button(this);
            paste.setId(R.id.paste_code);
            paste.setText(R.string.qr_paste);
            paste.setAllCaps(false);
            paste.setOnClickListener(v -> {
                if (!connect.isEnabled() || !canReadQr()) return;
                // Only plain text on explicit tap. Never resolve a clipboard URI or intent.
                String raw = null;
                try {
                    ClipData clip = getSystemService(ClipboardManager.class).getPrimaryClip();
                    if (clip != null && clip.getItemCount() == 1) {
                        CharSequence value = clip.getItemAt(0).getText();
                        if (value != null && value.length() <= NativeEnrollmentQr.LIMIT) raw = value.toString();
                    }
                } catch (RuntimeException unavailable) { /* no clipboard access */ }
                if (raw == null) qrError(R.string.qr_invalid);
                else reviewQr(raw);
            });
            root.addView(paste);
            TextView alternate = new TextView(this);
            alternate.setText(R.string.qr_alternative);
            alternate.setPadding(0, gap, 0, 0);
            root.addView(alternate);
        }
        EditText url = new EditText(this);
        url.setSingleLine(true);
        url.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI
                | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        url.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        url.setSaveEnabled(false);
        url.setHint(R.string.invitation);
        root.addView(url);

        connect.setText(R.string.connect);
        connect.setOnClickListener(view -> {
            if (shellOpening || origin != null) return;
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
        if(BuildConfig.KOT_SIGNED_SHELL){
            Button privateCa=new Button(this);
            privateCa.setId(R.id.manual_ca);
            privateCa.setText(privateCaText(0));
            privateCa.setOnClickListener(v->{if(connect.isEnabled()&&origin==null)enrollPrivateCa(url.getText().toString(),false);});
            root.addView(privateCa);
        }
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
        ScrollView scroll = new ScrollView(this);
        scroll.addView(root);
        setContentView(scroll);
    }

    private boolean canReadQr() {
        return BuildConfig.KOT_SIGNED_SHELL && origin == null && !privateMode() && !shellOpening
                && !NativeCookieGate.busy() && !isDestroyed() && !isFinishing() && !prefs.getBoolean("erasing", false);
    }

    private void startCamera() {
        if (!canReadQr()) return;
        camera = new NativeQrCamera(this, raw -> {
            camera = null;
            if (raw == null) qrError(R.string.qr_camera_error);
            else reviewQr(raw);
        });
    }

    private void qrError(int message) {
        if (canReadQr()) new AlertDialog.Builder(this).setMessage(message).setPositiveButton(android.R.string.ok, null).show();
    }

    private void reviewQr(String raw) {
        if (!canReadQr()) return;
        shellOpening = true;
        AlertDialog loading = new AlertDialog.Builder(this).setMessage(R.string.qr_check).setCancelable(false).show();
        qrDialog = loading;
        new Thread(() -> {
            NativeEnrollmentQr candidate = null;
            try { candidate = NativeEnrollmentQr.parse(raw); }
            catch (Exception rejected) { /* never include input or certificate in diagnostics */ }
            final NativeEnrollmentQr qr = candidate;
            runOnUiThread(() -> {
                shellOpening = false;
                if (qrDialog != loading) return;
                loading.dismiss();
                qrDialog = null;
                if (!canReadQr()) return;
                if (qr == null) { qrError(R.string.qr_invalid); return; }
                int title = qr.invitation.getRawFragment() == null ? R.string.qr_server : R.string.qr_invitation;
                String pin = qr.fingerprint.replaceAll("(.{8})(?!$)", "$1 ");
                AlertDialog review = new AlertDialog.Builder(this).setTitle(title)
                        .setMessage(getString(R.string.qr_confirm, qr.trust.origin(), pin))
                        .setNegativeButton(android.R.string.cancel, null).setPositiveButton(R.string.qr_trust, null).create();
                qrDialog = review;
                review.setOnDismissListener(ignored -> { if (qrDialog == review) qrDialog = null; });
                review.setOnShowListener(ignored -> review.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
                    if (!canReadQr() || qrDialog != review) return;
                    review.setMessage(getString(R.string.qr_check));
                    verifyEnrollment(review, qr.invitation, false, qr.fingerprint, null, qr.trust);
                }));
                review.show();
            });
        }, "kot-qr-review").start();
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
        if(qrDialog!=null){qrDialog.dismiss();qrDialog=null;}
        if(discovery!=null){discovery.cancel();discovery=null;}
        if(discoveryDialog!=null){discoveryDialog.dismiss();discoveryDialog=null;}
        super.onStop();
    }

    private static Verification verifyServer(URI invitation) {return verifyServer(invitation,null);}

    private static Verification verifyServer(URI invitation,NativePrivateCa trust) {
        HttpsURLConnection connection = null;
        try {
            // Do not send the invitation fragment or WebView cookies.
            // Retain platform hostname and certificate-chain validation.
            URI health = PrivateOrigin.health(invitation);
            connection = trust==null?(HttpsURLConnection)health.toURL().openConnection(Proxy.NO_PROXY):trust.openHealth();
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

    private boolean privateMode(){return prefs.contains("private_ca_record")||prefs.contains("private_ca_pin");}

    private NativePrivateCa restorePrivateCa(){
        try{
            String record=prefs.getString("private_ca_record",""),pin=prefs.getString("private_ca_pin","");
            if(record.length()>88000)return null;
            return NativePrivateCa.restore(origin,java.util.Base64.getDecoder().decode(record),pin);
        }catch(Exception rejected){return null;} // preserve offline access, never downgrade TLS
    }

    private String privateCaText(int index){
        switch(getResources().getConfiguration().getLocales().get(0).getLanguage()){
            case "fr":return new String[]{"Autorité HTTPS privée","Demande au parent le certificat CA public (PEM) et vérifie son empreinte SHA-256 par un canal indépendant. Ne colle jamais de clé privée.","Empreinte SHA-256 (64 caractères hexadécimaux)","Certificat CA public (PEM)","Certificat ou serveur non vérifié. Aucun changement de confiance.","Renouveler l'autorité HTTPS privée"}[index];
            case "nl":return new String[]{"Privé-HTTPS-certificaatautoriteit","Vraag een ouder om het publieke CA-certificaat (PEM) en controleer de SHA-256-vingerafdruk via een onafhankelijk kanaal. Plak nooit een privésleutel.","SHA-256-vingerafdruk (64 hexadecimale tekens)","Publiek CA-certificaat (PEM)","Certificaat of server niet geverifieerd. Vertrouwen ongewijzigd.","Privé-HTTPS-certificaatautoriteit vernieuwen"}[index];
            case "de":return new String[]{"Private HTTPS-Zertifizierungsstelle","Bitte einen Elternteil um das öffentliche CA-Zertifikat (PEM) und prüfe den SHA-256-Fingerabdruck über einen unabhängigen Kanal. Niemals einen privaten Schlüssel einfügen.","SHA-256-Fingerabdruck (64 Hexzeichen)","Öffentliches CA-Zertifikat (PEM)","Zertifikat oder Server nicht verifiziert. Vertrauen unverändert.","Private HTTPS-Zertifizierungsstelle erneuern"}[index];
            default:return new String[]{"Private HTTPS authority","Ask a parent for the public CA certificate (PEM) and verify its SHA-256 fingerprint through an independent channel. Never paste a private key.","SHA-256 fingerprint (64 hexadecimal characters)","Public CA certificate (PEM)","Certificate or server not verified. Trust unchanged.","Renew private HTTPS authority"}[index];
        }
    }

    private void enrollPrivateCa(String address,boolean rotate){
        if(!BuildConfig.KOT_SIGNED_SHELL||shellOpening||NativeCookieGate.busy()||prefs.getBoolean("erasing",false))return;
        final URI invitation;
        final String candidate;
        try{
            invitation=PrivateOrigin.invitation(address);
            candidate=PrivateOrigin.from(invitation);
            if(rotate&&(!privateMode()||!candidate.equals(origin)))return;
            if(!rotate&&origin!=null)return;
        }catch(IllegalArgumentException ex){new AlertDialog.Builder(this).setMessage(R.string.bad_invitation).setPositiveButton(android.R.string.ok,null).show();return;}
        LinearLayout form=layout(16);
        TextView notice=new TextView(this);notice.setText(privateCaText(1));form.addView(notice);
        EditText pin=new EditText(this);pin.setSingleLine(true);pin.setSaveEnabled(false);
        pin.setHint(privateCaText(2));pin.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(64)});form.addView(pin);
        EditText pem=new EditText(this);pem.setSaveEnabled(false);pem.setHint(privateCaText(3));pem.setMinLines(4);
        pem.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(100000)});form.addView(pem);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(rotate?privateCaText(5):privateCaText(0))
                .setView(form).setNegativeButton(android.R.string.cancel,null).setPositiveButton(android.R.string.ok,null).create();
        dialog.setOnShowListener(v->dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(button->{
            if(shellOpening)return;
            String fingerprint=pin.getText().toString().trim().toLowerCase(java.util.Locale.ROOT),certificate=pem.getText().toString();
            verifyEnrollment(dialog,invitation,rotate,fingerprint,certificate,null);
        }));
        dialog.show();
    }

    // The health check starts only after the parent has explicitly accepted the authority.
    private void verifyEnrollment(AlertDialog dialog, URI invitation, boolean rotate, String fingerprint,
                                  String certificate, NativePrivateCa qrTrust) {
        final String candidate=PrivateOrigin.from(invitation);
        traceEnrollment("verification_started");
        shellOpening=true;dialog.setCancelable(false);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(false);dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setEnabled(false);
        new Thread(()->{
            String record=null;
            try{
                NativePrivateCa verified=qrTrust!=null?qrTrust:NativePrivateCa.enroll(candidate,NativeApiPolicy.pem(certificate),fingerprint);
                Verification result=verifyServer(invitation,verified);
                traceEnrollment("server_"+result.name());
                if(result==Verification.OK)
                    record=java.util.Base64.getEncoder().encodeToString(verified.enrollmentRecord());
            }catch(Exception rejected){traceEnrollment("verification_exception");}
            final String enrolled=record;
            runOnUiThread(()->{
                shellOpening=false;
                if((qrTrust!=null&&qrDialog!=dialog)||isFinishing()||isDestroyed()||prefs.getBoolean("erasing",false)){traceEnrollment("activity_inactive");dialog.dismiss();return;}
                if(enrolled==null||NativeCookieGate.busy()||(rotate?(!candidate.equals(origin)||!privateMode()||privateTransport!=null&&!privateTransport.idle()):origin!=null)){
                    traceEnrollment("enrollment_refused");
                    dialog.dismiss();new AlertDialog.Builder(this).setMessage(privateCaText(4)).setPositiveButton(android.R.string.ok,null).show();return;
                }
                if(!prefs.edit().putString("origin",candidate).putString("private_ca_record",enrolled)
                        .putString("private_ca_pin",fingerprint).commit()){
                    traceEnrollment("preferences_failed");
                    dialog.dismiss();new AlertDialog.Builder(this).setMessage(privateCaText(4)).setPositiveButton(android.R.string.ok,null).show();return;
                }
                traceEnrollment("preferences_committed");
                closeWebView();origin=candidate;dialog.dismiss();
                open(rotate?origin+"/":invitation.toString());
            });
        },"kot-private-ca-enrollment").start();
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
        if(privateMode()&&!signed){showShellFailure(true);return false;}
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
        if(!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)||
                (privateMode()&&!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))){showShellFailure(false);return;}
        traceEnrollment("shell_loading");
        shellOpening=true;
        final String expectedOrigin=origin;
        TextView loading=new TextView(this);loading.setText(R.string.app_name);setContentView(loading);
        new Thread(()->{
            VerifiedShellStore.LoadedShell verified=null;
            try{verified=NativeShellWeb.load(this);}catch(Exception rejected){/* fail closed */}
            final VerifiedShellStore.LoadedShell shell=verified;
            runOnUiThread(()->{
                shellOpening=false;
                if(isFinishing()||isDestroyed()||prefs.getBoolean("erasing",false)||!java.util.Objects.equals(expectedOrigin,origin)){traceEnrollment("shell_inactive");return;}
                if(shell==null){traceEnrollment("shell_verification_failed");showShellFailure(false);return;}
                traceEnrollment("shell_verified");
                try{openWeb(url,shell);traceEnrollment("webview_opened");}catch(RuntimeException rejected){traceEnrollment("webview_open_failed");closeWebView();showShellFailure(false);}
            });
        },"kot-verified-shell").start();
    }

    private void openWeb(String url, VerifiedShellStore.LoadedShell shell) {
        final String shellOrigin=origin;
        final boolean nativeHttps=privateMode();
        if(NativeCookieGate.busy())throw new IllegalStateException("Cookie write pending");
        if(nativeHttps&&shell==null)throw new IllegalStateException("Private HTTPS requires signed shell");
        web = new WebView(this);
        NativePrivateCa trust=nativeHttps?restorePrivateCa():null;
        if(nativeHttps)privateTransport=new NativePrivateTransport(shellOrigin,trust);
        final NativePrivateTransport transport=privateTransport;
        if(shell!=null)backupExport=new NativeBackupExport(this,shellOrigin,trust,nativeHttps);
        final NativeBackupExport backup=backupExport;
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

        if(shell!=null)WebViewCompat.addDocumentStartJavaScript(web,"Object.defineProperty(window,'__kotNativeVerifiedShell',{value:true});Object.defineProperty(window,'__kotAndroidBackup',{value:true});"+
                (nativeHttps?"Object.defineProperty(window,'__kotAndroidNativeTransport',{value:true});":""),Collections.singleton(shellOrigin));
        if(backup!=null&&WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))
            WebViewCompat.addWebMessageListener(web,"KotBackup",Collections.singleton(shellOrigin),
                (view,message,source,isMain,reply)->{
                    if(view==web&&isMain&&!prefs.getBoolean("erasing",false)&&matchesOrigin(source.toString()))
                        backup.receive(message.getData(),reply);
                });
        if(nativeHttps)WebViewCompat.addWebMessageListener(web,"KotTransport",Collections.singleton(shellOrigin),
                (view,message,source,isMain,reply)->{
                    if(view==web&&isMain&&!prefs.getBoolean("erasing",false)&&matchesOrigin(source.toString()))
                        transport.receive(message.getData(),reply);
                });
        if(shell!=null){
            imports=new NativeImportChooser(this,shellOrigin);
            web.setWebChromeClient(imports);
        }
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest request){
                return shell==null?null:NativeShellWeb.intercept(MainActivity.this,shellOrigin,shell,request,nativeHttps);
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if(shell!=null&&view==web&&request.isForMainFrame()&&request.hasGesture()&&"GET".equals(request.getMethod())
                        &&!prefs.getBoolean("erasing",false)&&shellOrigin.equals(origin)
                        &&NativeOAuthRoute.allows(shellOrigin,request.getUrl().toString())){
                    try{
                        android.content.Intent intent=new android.content.Intent(android.content.Intent.ACTION_VIEW,request.getUrl());
                        intent.addCategory(android.content.Intent.CATEGORY_BROWSABLE);
                        startActivity(intent);
                    }catch(android.content.ActivityNotFoundException ignored){}
                    return true; // never render provider documents inside the signed shell
                }
                if(shell!=null&&request.isForMainFrame())return NativeShellRoute.decide(shellOrigin,request.getUrl().toString(),request.getMethod(),true).kind!=NativeShellRoute.Kind.SIGNED;
                return !matchesOrigin(request.getUrl().toString());
            }

            @Override public void onPageStarted(WebView view, String url, Bitmap favicon) {
                if (view != web) return;
                if(imports!=null)imports.cancel();
                if(transport!=null)transport.navigationStarted();
                if(backup!=null)backup.navigationStarted();
                if (!matchesOrigin(url)||(shell!=null&&NativeShellRoute.decide(shellOrigin,url,"GET",true).kind!=NativeShellRoute.Kind.SIGNED)) { view.stopLoading(); return; }
                showFailure(false);
            }
            @Override public void onPageCommitVisible(WebView view,String url){
                if(view!=web||backup==null||!matchesOrigin(url))return;
                try{
                    URI page=URI.create(url);
                    if("/".equals(page.getRawPath())&&page.getRawQuery()==null&&
                        NativeShellRoute.decide(shellOrigin,url,"GET",true).kind==NativeShellRoute.Kind.SIGNED)
                        backup.navigationCommitted();
                }catch(IllegalArgumentException ignored){}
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
                // The renderer is gone. Never invoke a pending callback on it.
                if (current) {imports=null;web = null;if(privateTransport!=null){privateTransport.close();privateTransport=null;}if(backupExport!=null){backupExport.close();backupExport=null;}}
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
                if(imports!=null)imports.cancel();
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
        String reminders=getString(enabled ? R.string.disable_reminders : R.string.enable_reminders);
        String[] items=privateMode()&&!PrivateOrigin.privateIpv4(URI.create(origin).getHost())?new String[]{reminders,getString(R.string.forget_server),privateCaText(5)}
                :new String[]{reminders,getString(R.string.forget_server)};
        new AlertDialog.Builder(this).setItems(items, (dialog, selected) -> {
            if (selected == 0) setReminders(!enabled);
            else if(selected==2)enrollPrivateCa(origin+"/",true);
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
        if (code == REQUEST_CAMERA) {
            if (results.length == 1 && results[0] == PackageManager.PERMISSION_GRANTED) startCamera();
            else qrError(R.string.qr_camera_error);
        }
        if (code == REQUEST_NOTIFICATIONS) NativeState.setReminders(this, ReminderReceiver.canPost(this));
    }

    private void forgetServer() {
        // Do not race an asynchronous native CookieManager write with erase.
        if(NativeCookieGate.busy()||privateTransport!=null&&!privateTransport.idle()){
            new AlertDialog.Builder(this).setMessage(connectionNotice()).setPositiveButton(android.R.string.ok,null).show();
            return;
        }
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

    boolean canImport(WebView view,String expectedOrigin){
        return view!=null&&view==web&&expectedOrigin.equals(origin)&&!failed&&!isFinishing()
            &&!isDestroyed()&&!prefs.getBoolean("erasing",false);
    }

    // One sequence shared with backup exports, including after recreation.
    int allocateDocumentRequest(){
        if(nextBackupRequest>65534)throw new IllegalStateException("Document request IDs exhausted");
        return nextBackupRequest++;
    }

    @Override protected void onSaveInstanceState(Bundle state){
        state.putInt("nextBackupRequest",nextBackupRequest);
        super.onSaveInstanceState(state);
    }

    @Override protected void onActivityResult(int requestCode,int resultCode,android.content.Intent data){
        super.onActivityResult(requestCode,resultCode,data);
        if(imports!=null)imports.result(web,requestCode,resultCode,data);
        if(backupExport!=null)backupExport.result(requestCode,resultCode,data);
    }

    private void closeWebView() {
        if(imports!=null){imports.cancel();imports=null;}
        if(backupExport!=null){backupExport.close();backupExport=null;}
        if(privateTransport!=null){privateTransport.close();privateTransport=null;}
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
        if (camera != null) { camera.close(); camera = null; }
        super.onPause();
        if (web != null) CookieManager.getInstance().flush();
    }

    @Override protected void onDestroy() {
        if(migration!=null){migration.cancel();migration=null;}
        closeWebView();
        super.onDestroy();
    }
}
