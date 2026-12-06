package org.kidontrack.app;

import android.app.Activity;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityNodeInfo;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.EditText;
import androidx.test.platform.app.InstrumentationRegistry;
import junit.framework.TestCase;
import org.json.JSONObject;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Real UI, signed WebView, private HTTPS and persistent IndexedDB; hosted synthetic runner only. */
public final class NativeAssociatedDeviceTest extends TestCase {
    private final Instrumentation inst = InstrumentationRegistry.getInstrumentation();
    private final Context target = inst.getTargetContext();
    private Activity activity;
    private JSONObject fixture;

    private static <T extends View> void views(View view, Class<T> type, List<T> out) {
        if (type.isInstance(view)) out.add(type.cast(view));
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)view;
            for (int i=0; i<group.getChildCount(); i++) views(group.getChildAt(i), type, out);
        }
    }

    private static void nodes(AccessibilityNodeInfo node, List<AccessibilityNodeInfo> fields) {
        if (node == null) return;
        if (node.isEditable() && node.getClassName() != null && "android.widget.EditText".contentEquals(node.getClassName())) fields.add(node);
        for (int i=0; i<node.getChildCount(); i++) nodes(node.getChild(i), fields);
    }

    private static boolean setText(AccessibilityNodeInfo field, String value) {
        Bundle args = new Bundle();
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, value);
        return field.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
    }

    private void enrollment(String pin, String pem) throws Exception {
        inst.runOnMainSync(() -> {
            List<EditText> fields = new ArrayList<>();
            List<Button> buttons = new ArrayList<>();
            View root = activity.findViewById(android.R.id.content);
            views(root, EditText.class, fields); views(root, Button.class, buttons);
            assertEquals(1, fields.size()); assertTrue(buttons.size() >= 2);
            fields.get(0).setText(fixture.optString("invitation"));
            buttons.get(1).performClick(); // private authority, not system trust
        });
        long end = SystemClock.elapsedRealtime() + 10000;
        while (SystemClock.elapsedRealtime() < end) {
            AccessibilityNodeInfo root = inst.getUiAutomation().getRootInActiveWindow();
            List<AccessibilityNodeInfo> fields = new ArrayList<>(); nodes(root, fields);
            if (root != null && fields.size() == 2) {
                List<AccessibilityNodeInfo> ok = root.findAccessibilityNodeInfosByViewId("android:id/button1");
                if (ok.size() == 1) {
                    assertTrue("CA fingerprint field", setText(fields.get(0), pin));
                    assertTrue("CA certificate field", setText(fields.get(1), pem));
                    assertTrue("Confirm CA enrollment", ok.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK));
                    return;
                }
            }
            SystemClock.sleep(200);
        }
        fail("Enrollment dialog unavailable");
    }

    private void rejected() {
        long end = SystemClock.elapsedRealtime() + 20000;
        while (SystemClock.elapsedRealtime() < end) {
            AccessibilityNodeInfo root = inst.getUiAutomation().getRootInActiveWindow();
            List<AccessibilityNodeInfo> fields = new ArrayList<>(); nodes(root, fields);
            if (root != null && fields.isEmpty()) {
                List<AccessibilityNodeInfo> ok = root.findAccessibilityNodeInfosByViewId("android:id/button1");
                if (ok.size() == 1 && ok.get(0).isEnabled()) {
                    assertFalse(NativeState.prefs(target).contains("origin"));
                    assertFalse(NativeState.prefs(target).contains("private_ca_record"));
                    assertTrue(ok.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK));
                    inst.waitForIdleSync(); return;
                }
            }
            SystemClock.sleep(200);
        }
        fail("Unverified authority was not explicitly rejected");
    }

    private String evaluate(String source) throws Exception {
        AtomicReference<String> result = new AtomicReference<>();
        CountDownLatch done = new CountDownLatch(1);
        inst.runOnMainSync(() -> {
            List<WebView> web = new ArrayList<>();
            views(activity.findViewById(android.R.id.content), WebView.class, web);
            if (web.size() != 1) { done.countDown(); return; }
            web.get(0).evaluateJavascript(source, value -> { result.set(value); done.countDown(); });
        });
        assertTrue("WebView evaluation timed out", done.await(5, TimeUnit.SECONDS));
        return result.get();
    }

    // Read-only, bounded diagnostics for the synthetic fixture. Do not dump
    // WebView storage, URLs, credentials, grant strings or operation IDs.
    private String diagnostics() {
        try {
            String value=evaluate("""
                (()=>{try{
                    const s=OfflineWindow.get(),w=s?.window,now=Date.now();
                    return JSON.stringify({now,hidden:document.hidden,online:navigator.onLine,
                        associated:typeof paired!=='undefined'&&paired===true,
                        locked:OfflineWindow.isLocked(),stored:!!s,
                        count:Array.isArray(w?.tasks)?w.tasks.length:null,
                        onlyFixtureTitle:Array.isArray(w?.tasks)&&w.tasks.every(t=>t.title==='Q2 routine'),
                        queue:Array.isArray(s?.queue)?s.queue.length:null,
                        fresh:!!w&&OfflineWindow.fresh(w),
                        issuedDeltaMs:w?Date.parse(w.issued_at)-now:null,
                        expiryRemainingMs:w?Date.parse(w.expires_at)-now:null});
                }catch(e){return JSON.stringify({probeFailed:true})}})()
                """);
            String memory=value!=null&&value.length()<=2048?value:"unavailable";
            // Inspect the existing record without creating a database, changing
            // its version or writing anything. Distinguish disk from renderer.
            evaluate("""
                (()=>{window.__kotQ2DiskSummary=null;
                    if(typeof indexedDB.databases!=='function'){
                        window.__kotQ2DiskSummary={unsupported:true};return true;
                    }
                    indexedDB.databases().then(dbs=>{
                        if(!dbs.some(d=>d.name==='kot-offline-window-v1')){
                            window.__kotQ2DiskSummary={database:false};return;
                        }
                        const req=indexedDB.open('kot-offline-window-v1');
                        req.onupgradeneeded=()=>req.transaction.abort();
                        req.onerror=req.onblocked=()=>{window.__kotQ2DiskSummary={readFailed:true}};
                        req.onsuccess=()=>{
                            const db=req.result;
                            try{
                                const tx=db.transaction('state','readonly');
                                const read=tx.objectStore('state').get('current');
                                read.onsuccess=()=>{
                                    const raw=read.result,w=raw?.window;
                                    window.__kotQ2DiskSummary={database:true,record:!!raw,
                                        generationMatches:!!raw&&raw.generation===localStorage.getItem('kot-offline-generation'),
                                        count:Array.isArray(w?.tasks)?w.tasks.length:null,
                                        queue:Array.isArray(raw?.queue)?raw.queue.length:null,
                                        revocationMarker:!!raw?.revocation_marker,
                                        fresh:!!w&&OfflineWindow.fresh(w)};
                                };
                                tx.oncomplete=()=>db.close();
                                tx.onerror=tx.onabort=()=>{db.close();window.__kotQ2DiskSummary={readFailed:true}};
                            }catch(e){db.close();window.__kotQ2DiskSummary={readFailed:true}}
                        };
                    }).catch(()=>{window.__kotQ2DiskSummary={readFailed:true}});
                    return true;
                })()
                """);
            long end=SystemClock.elapsedRealtime()+5000;
            while(SystemClock.elapsedRealtime()<end){
                String disk=evaluate("window.__kotQ2DiskSummary===null?null:JSON.stringify(window.__kotQ2DiskSummary)");
                if(disk!=null&&!disk.equals("null")&&disk.length()<=2048)return memory+" disk="+disk;
                SystemClock.sleep(200);
            }
            return memory+" disk=unavailable";
        } catch(Exception|AssertionError ignored) { return "unavailable"; }
    }

    private void await(String label, String condition) throws Exception {
        long end = SystemClock.elapsedRealtime() + 90000;
        String script = "(()=>{try{return !!(" + condition + ")}catch(e){return false}})()";
        while (SystemClock.elapsedRealtime() < end) {
            if ("true".equals(evaluate(script))) return;
            SystemClock.sleep(250);
        }
        fail(label + " [Q2 diagnostics: " + diagnostics() + "]");
    }

    private String signedDocument() throws Exception {
        return "window.__kotNativeVerifiedShell===true&&window.__kotAndroidNativeTransport===true&&location.origin==="
                + JSONObject.quote(fixture.getString("origin"));
    }

    private String account() throws Exception {
        return signedDocument() + "&&me?.id===" + fixture.getInt("uid");
    }

    public void testLifecyclePhase() throws Exception {
        Bundle args = InstrumentationRegistry.getArguments();
        assertEquals("1", args.getString("kotSynthetic"));
        assertTrue(BuildConfig.KOT_SIGNED_SHELL);
        String phase = args.getString("kotPhase", "");
        fixture = new JSONObject(new String(Files.readAllBytes(new File(target.getFilesDir(), "kot-q2-fixture.json").toPath()), StandardCharsets.UTF_8));
        String id = Integer.toString(fixture.getInt("occurrence"));
        String off = "document.querySelector('[data-off-window=\"" + id + "\"]')";
        String online = "document.querySelector('[data-action=toggle][data-id=\"" + id + "\"]')";
        String saved = "OfflineWindow.get()";
        String op = saved + ".queue[0]";
        File receipt = new File(target.getFilesDir(), "kot-q2-operation.json");
        activity = inst.startActivitySync(new Intent(target, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            if (phase.equals("associate")) {
                assertFalse(NativeState.prefs(target).contains("origin"));
                AccessibilityServiceInfo info = inst.getUiAutomation().getServiceInfo();
                assertNotNull("Accessibility service required", info);
                info.flags |= AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
                inst.getUiAutomation().setServiceInfo(info);
                enrollment("0000000000000000000000000000000000000000000000000000000000000000", fixture.getString("pem")); rejected();
                enrollment(fixture.getString("otherPin"), fixture.getString("otherPem")); rejected();
                enrollment(fixture.getString("pin"), fixture.getString("pem"));
                await("Real invitation form", "document.querySelector('#pair-token')?.value===" + JSONObject.quote(fixture.getString("token")));
                assertEquals("true", evaluate("(()=>{document.querySelector('#pair-form button').click();return true})()"));
                await("Associated dashboard", account() + "&&paired===true&&!offlineMode&&" + online + "?.getAttribute('aria-pressed')==='false'");
                await("Stored 30-day child window", saved + "?.window.tasks.length===30&&" + saved + ".window.tasks.every(t=>t.title==='Q2 routine')&&" + saved + ".queue.length===0&&OfflineWindow.fresh(" + saved + ".window)");
                assertEquals(fixture.getString("pin"), NativeState.prefs(target).getString("private_ca_pin", ""));
            } else if (phase.equals("offline")) {
                await("Associated cold start without server", account() + "&&offlineMode&&" + saved + "?.paired===true&&" + off + "&&!" + off + ".checked&&!" + off + ".disabled");
                assertEquals("true", evaluate("(()=>{" + off + ".click();return true})()"));
                await("Durable local task", saved + "?.queue.length===1&&" + op + ".occurrence===" + id + "&&" + off + "?.checked===true");
                String value = evaluate(op + ".id");
                assertTrue(value != null && value.matches("\"[A-Za-z0-9_-]{16,128}\""));
                Files.write(receipt.toPath(), value.getBytes(StandardCharsets.UTF_8));
            } else if (List.of("persist", "persistMarker", "persistCorrupt", "persistEvicted").contains(phase)) {
                String expected = new String(Files.readAllBytes(receipt.toPath()), StandardCharsets.UTF_8);
                await("Same operation after process restart", account() + "&&offlineMode&&" + saved + "?.paired===true&&" + saved + "?.queue.length===1&&" + op + ".id===" + expected + "&&" + op + ".occurrence===" + id + "&&" + off + "?.checked===true");
            } else if (phase.equals("reconnect")) {
                await("Automatic sync and same account", account() + "&&paired===true&&!offlineMode&&" + saved + "?.queue.length===0&&" + online + "?.getAttribute('aria-pressed')==='true'");
            } else if (phase.equals("revoked") || phase.equals("revokedOffline")) {
                await("Revoked account no longer accessible", signedDocument() + "&&document.querySelector('#login')&&me===null&&OfflineWindow.isLocked()&&!OfflineWindow.get()&&!document.querySelector('[data-off-window]')");
            } else fail("Unknown lifecycle phase");
            inst.waitForIdleSync();
        } finally {
            inst.runOnMainSync(activity::finish);
            inst.waitForIdleSync();
        }
    }
}
