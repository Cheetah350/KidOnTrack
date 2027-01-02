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
            assertTrue(activity.findViewById(R.id.manual_ca).performClick());
        });
        fillEnrollment(pin, pem);
    }

    private void fillEnrollment(String pin, String pem) {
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

    private void rotationDialog(String pin, String pem) {
        inst.runOnMainSync(() -> {
            List<Button> buttons = new ArrayList<>();
            views(activity.findViewById(android.R.id.content), Button.class, buttons);
            List<Button> settings = new ArrayList<>();
            for (Button button : buttons)
                if (button.getText().toString().equals(target.getString(R.string.device_settings))) settings.add(button);
            assertEquals(1, settings.size());
            assertTrue(settings.get(0).performClick());
        });
        long end = SystemClock.elapsedRealtime() + 10000;
        List<String> labels = List.of("Renew private HTTPS authority", "Renouveler l'autorité HTTPS privée",
                "Privé-HTTPS-certificaatautoriteit vernieuwen", "Private HTTPS-Zertifizierungsstelle erneuern");
        while (SystemClock.elapsedRealtime() < end) {
            AccessibilityNodeInfo root = inst.getUiAutomation().getRootInActiveWindow();
            if (root != null) {
                List<AccessibilityNodeInfo> matches = new ArrayList<>();
                for (String label : labels)
                    for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText(label))
                        if (node.getText() != null && label.contentEquals(node.getText()) && node.isEnabled() && node.isClickable()) matches.add(node);
                if (matches.size() == 1) {
                    assertTrue(matches.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK));
                    fillEnrollment(pin, pem); return;
                }
            }
            SystemClock.sleep(200);
        }
        fail("Private authority renewal action unavailable");
    }

    private void rejected() {
        rejected(null, null, null);
    }

    private void rejected(String origin, String pin, String record) {
        long end = SystemClock.elapsedRealtime() + 20000;
        while (SystemClock.elapsedRealtime() < end) {
            AccessibilityNodeInfo root = inst.getUiAutomation().getRootInActiveWindow();
            List<AccessibilityNodeInfo> fields = new ArrayList<>(); nodes(root, fields);
            if (root != null && fields.isEmpty()) {
                List<AccessibilityNodeInfo> ok = root.findAccessibilityNodeInfosByViewId("android:id/button1");
                if (ok.size() == 1 && ok.get(0).isEnabled()) {
                    // Boolean equality avoids printing a certificate or origin on failure.
                    assertTrue(java.util.Objects.equals(origin, NativeState.prefs(target).getString("origin", null)));
                    assertTrue(java.util.Objects.equals(pin, NativeState.prefs(target).getString("private_ca_pin", null)));
                    assertTrue(java.util.Objects.equals(record, NativeState.prefs(target).getString("private_ca_record", null)));
                    assertTrue(ok.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK));
                    inst.waitForIdleSync(); return;
                }
            }
            SystemClock.sleep(200);
        }
        fail("Unverified authority was not explicitly rejected ["+nativeDiagnostics()+"]");
    }

    private String evaluate(String source) throws Exception {
        return evaluate(source, false);
    }

    private String evaluate(String source, boolean invitationProbe) throws Exception {
        AtomicReference<String> result = new AtomicReference<>();
        CountDownLatch done = new CountDownLatch(1);
        activity.runOnUiThread(() -> {
            List<WebView> web = new ArrayList<>();
            views(activity.findViewById(android.R.id.content), WebView.class, web);
            // The initial about:blank renderer can be replaced during loadUrl,
            // dropping its callback. Never issue an action against that document.
            if (web.size() != 1 || web.get(0).getProgress() != 100 ||
                    !"https".equals(android.net.Uri.parse(String.valueOf(web.get(0).getUrl())).getScheme())) {
                done.countDown();
                return;
            }
            web.get(0).evaluateJavascript(source, value -> { result.set(value); done.countDown(); });
        });
        if (!done.await(5, TimeUnit.SECONDS)) {
            // A cold navigation can discard a read callback even at 100%.
            // Only poll the invitation predicate again within its original
            // deadline. Never repeat a click, a request or a submission.
            if (invitationProbe) return null;
            fail("WebView evaluation timed out");
        }
        return result.get();
    }

    // Read-only, bounded diagnostics for the synthetic fixture. Do not dump
    // WebView storage, URLs, credentials, grant strings or operation IDs.
    private String nativeDiagnostics() {
        String trace=activity instanceof MainActivity?((MainActivity)activity).enrollmentDiagnostics():"unavailable";
        AtomicReference<String> ui=new AtomicReference<>("unavailable");
        CountDownLatch done=new CountDownLatch(1);
        if(activity!=null)activity.runOnUiThread(()->{
            try{
                List<WebView> web=new ArrayList<>();
                views(activity.findViewById(android.R.id.content),WebView.class,web);
                ui.set("finishing="+activity.isFinishing()+" destroyed="+activity.isDestroyed()+" webviews="+web.size());
            }finally{done.countDown();}
        });
        try{done.await(5,TimeUnit.SECONDS);}catch(InterruptedException interrupted){Thread.currentThread().interrupt();}
        android.content.SharedPreferences prefs=NativeState.prefs(target);
        return "native elapsed="+SystemClock.elapsedRealtime()+" originStored="+prefs.contains("origin")+
                " recordStored="+prefs.contains("private_ca_record")+" pinStored="+prefs.contains("private_ca_pin")+
                " ui="+ui.get()+" trace="+trace;
    }

    private void reportInvitation() throws Exception {
        String signed=evaluate("!!("+signedDocument()+")");
        String present=evaluate("!!document.querySelector('#pair-token')");
        String matches=evaluate("document.querySelector('#pair-token')?.value==="+JSONObject.quote(fixture.getString("token")));
        Bundle status=new Bundle();
        status.putString("kotQ2Enrollment",nativeDiagnostics()+" signed="+"true".equals(signed)+
                " fieldPresent="+"true".equals(present)+" fieldMatches="+"true".equals(matches));
        inst.sendStatus(2,status);
        assertEquals("true",signed);assertEquals("true",present);assertEquals("true",matches);
    }

    private String diagnostics() {
        String nativeState=nativeDiagnostics();
        try {
            String value=evaluate("""
                (()=>{try{
                    const s=OfflineWindow.get(),w=s?.window,now=Date.now();
                    return JSON.stringify({now,hidden:document.hidden,online:navigator.onLine,
                        pairVisible:!!document.querySelector('#pair-form'),
                        pairError:!!document.querySelector('#pair-error')?.textContent,
                        pairBusy:!!document.querySelector('#pair-form button:disabled'),
                        loginVisible:!!document.querySelector('#login'),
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
                if(disk!=null&&!disk.equals("null")&&disk.length()<=2048)return nativeState+" renderer="+memory+" disk="+disk;
                SystemClock.sleep(200);
            }
            return nativeState+" renderer="+memory+" disk=unavailable";
        } catch(Exception|AssertionError ignored) { return nativeState+" renderer=unavailable"; }
    }

    private void await(String label, String condition) throws Exception {
        long end = SystemClock.elapsedRealtime() + 90000;
        String script = "(()=>{try{return !!(" + condition + ")}catch(e){return false}})()";
        while (SystemClock.elapsedRealtime() < end) {
            try{if ("true".equals(evaluate(script))) return;}
            catch(AssertionError failed){fail(label+" [Q2 diagnostics: "+diagnostics()+"]");}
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

    private static final String SAVED = "OfflineWindow.get()";
    private static final String DRAFT = "Q2 offline draft sentinel";
    private static final String NO_DRAFT = "!JSON.stringify(OfflineWindow.get()).includes('" + DRAFT + "')&&" +
            "!Object.keys(localStorage).some(k=>String(localStorage.getItem(k)).includes('" + DRAFT + "'))";

    private void clickWhen(String label, String condition, String selector, String token) throws Exception {
        // State check, DOM readiness and click in the same evaluation.
        await(label, "(()=>{if(!(" + condition + "))return false;const b=document.querySelector(" + JSONObject.quote(selector) +
                ");if(!b||!b.isConnected||b.disabled||b.closest('[hidden]'))return false;" +
                (token == null ? "" : "const f=document.querySelector('#pair-token');if(!f||!f.isConnected||f.disabled||!f.form||f.form!==b.form)return false;f.value=" + JSONObject.quote(token) + ";") +
                "b.click();return true})()");
    }

    private void submitInvitation() throws Exception {
        String ready = signedDocument() + "&&document.readyState==='complete'&&!document.hidden&&" +
                "document.querySelector('#pair-token')?.value===" + JSONObject.quote(fixture.getString("token")) +
                "&&document.querySelector('#pair-form')?.checkValidity()===true";
        long end = SystemClock.elapsedRealtime() + 90000;
        String probe = "(()=>{try{return !!(" + ready + ")}catch(e){return false}})()";
        while (!"true".equals(evaluate(probe, true))) {
            if (SystemClock.elapsedRealtime() >= end)
                fail("Real invitation form [Q2 diagnostics: " + diagnostics() + "]");
            SystemClock.sleep(250);
        }
        reportInvitation();
        clickWhen("Exact invitation", ready, "#pair-form button", null);
    }

    private void ackParentWindow() throws Exception {
        await("Committed offline window acknowledged", "(()=>{if(window.__kotQ2ParentAck===true)return true;" +
                "if(!window.__kotQ2ParentAckInFlight){window.__kotQ2ParentAckInFlight=true;api('/offline/v1/status').then(v=>{window.__kotQ2ParentAck=!!v.synced_at}).catch(()=>{}).finally(()=>{window.__kotQ2ParentAckInFlight=false})}return false})()");
    }

    private void parentPhase(String phase) throws Exception {
        String parent = account() + "&&me.role==='parent'&&paired===true&&" + SAVED + "?.paired===true&&" +
                SAVED + ".user.id===me.id&&" + SAVED + ".user.role==='parent'&&" + SAVED + ".window.user_id===me.id&&" +
                SAVED + ".window.role==='parent'&&" + SAVED + ".window.tasks.length===60&&" +
                SAVED + ".window.tasks.filter(t=>t.title==='Q2 routine').length===30&&" +
                SAVED + ".window.tasks.filter(t=>t.title==='Other private routine').length===30&&" +
                SAVED + ".window.tasks.every(t=>!t.grant&&!t.undo_grant&&!t.checklist_grant)&&" +
                SAVED + ".queue.length===0&&OfflineWindow.fresh(" + SAVED + ".window)";
        if (phase.equals("parentAssociate")) {
            assertFalse(NativeState.prefs(target).contains("origin"));
            enrollment(fixture.getString("pin"), fixture.getString("pem"));
            submitInvitation();
            await("Parent planning and no child grants", parent + "&&!offlineMode&&AdminConnection.current()");
            ackParentWindow();
            assertEquals(fixture.getString("pin"), NativeState.prefs(target).getString("private_ca_pin", ""));
            return;
        }
        if (List.of("parentOffline", "parentPersist", "parentReconnect").contains(phase)) {
            boolean offline = !phase.equals("parentReconnect");
            String state = parent + (offline ? "&&offlineMode&&!AdminConnection.current()" : "&&!offlineMode&&AdminConnection.current()");
            clickWhen("Parent authenticated state and fresh planning", state + "&&!document.querySelector('#modal').open&&" + NO_DRAFT,
                    "#nav a[href='#today']", null);
            String dashboard = offline ? "&&document.querySelector('#parent-off-child')&&document.querySelector('#main').innerText.includes('Q2 routine')&&document.querySelector('#main').innerText.includes('Other private routine')&&!document.querySelector('[data-action=toggle],[data-off-window]')" : "";
            clickWhen("Parent dashboard", state + dashboard, "#nav a[href='#routines']", null);
            clickWhen("Real new routine form", state + "&&!document.querySelector('#modal').open", "[data-action=edit-routine][data-id=\"\"]", null);
            String ready = state + "&&document.querySelector('#modal').open&&document.querySelector('#f-name')?.value===''&&" +
                    "document.querySelector('#editor button[type=submit]')?.disabled===" + offline + "&&" + NO_DRAFT;
            if (!phase.equals("parentOffline")) {
                clickWhen("Fresh form and save availability", ready, "#cancel", null);
                return;
            }
            await("Empty read-only editor", ready);
            assertEquals("true", evaluate("(()=>{const n=document.querySelector('#f-name');n.value='" + DRAFT +
                    "';n.dispatchEvent(new Event('input',{bubbles:true}));return !document.querySelector('#editor').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))})()"));
            await("Blocked submission remains transient", state + "&&document.querySelector('#modal').open&&" +
                    "document.querySelector('#editor button[type=submit]')?.disabled===true&&document.querySelector('#f-name')?.value==='" + DRAFT + "'&&" + NO_DRAFT);
            return;
        }
        String id = Integer.toString(fixture.getInt("switch_occurrence"));
        String child = signedDocument() + "&&me?.id===" + fixture.getInt("switch_uid") + "&&me.role==='child'&&" +
                SAVED + "?.paired===true&&" + SAVED + ".user.id===me.id&&" + SAVED + ".user.role==='child'&&" +
                SAVED + ".window.user_id===me.id&&" + SAVED + ".window.role==='child'&&" + SAVED + ".window.tasks.length===30&&" +
                SAVED + ".window.tasks.every(t=>t.title==='Other private routine')&&" + SAVED + ".queue.length===0&&" +
                "OfflineWindow.fresh(" + SAVED + ".window)&&!document.querySelector('#main').innerText.includes('Q2 routine')&&" + NO_DRAFT;
        if (phase.equals("switchedOffline")) {
            await("Switched child's isolated cold start", child + "&&offlineMode&&document.querySelector('[data-off-window=\"" + id + "\"]')?.checked===false");
            return;
        }
        assertEquals("parentSwitch", phase);
        clickWhen("Explicit parent logout", parent + "&&!offlineMode&&AdminConnection.current()", "#logout", null);
        String loggedOut = signedDocument() + "&&me===null&&!OfflineWindow.get()";
        clickWhen("Parent data inaccessible before pairing", loggedOut + "&&document.querySelector('#login')&&!document.querySelector('#main').innerText.includes('Q2 routine')&&!document.querySelector('#main').innerText.includes('Other private routine')", "#pair-open", null);
        String token = fixture.getString("switch_token");
        assertTrue(token.matches("[A-Za-z0-9_-]{43}"));
        clickWhen("Explicit other-child invitation", loggedOut + "&&document.querySelector('#pair-token')", "#pair-form button", token);
        await("Only new child's data", child + "&&!offlineMode&&paired===true&&document.querySelector('[data-action=toggle][data-id=\"" + id + "\"]')?.getAttribute('aria-pressed')==='false'");
        ackParentWindow();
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
        File undoReceipt = new File(target.getFilesDir(), "kot-q2-undo.json");
        activity = inst.startActivitySync(new Intent(target, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            AccessibilityServiceInfo info = inst.getUiAutomation().getServiceInfo();
            assertNotNull("Accessibility service required", info);
            info.flags |= AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
            inst.getUiAutomation().setServiceInfo(info);
            if (List.of("parentAssociate", "parentOffline", "parentPersist", "parentReconnect", "parentSwitch", "switchedOffline").contains(phase)) {
                parentPhase(phase);
            } else if (phase.equals("associate")) {
                assertFalse(NativeState.prefs(target).contains("origin"));
                enrollment("0000000000000000000000000000000000000000000000000000000000000000", fixture.getString("pem")); rejected();
                enrollment(fixture.getString("otherPin"), fixture.getString("otherPem")); rejected();
                enrollment(fixture.getString("pin"), fixture.getString("pem"));
                submitInvitation();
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
            } else if (List.of("rejectHostname", "rejectExpired", "rejectRotated", "rotate").contains(phase)) {
                String expected = new String(Files.readAllBytes(receipt.toPath()), StandardCharsets.UTF_8);
                String pending = account() + "&&offlineMode&&" + saved + "?.paired===true&&" + saved + ".queue.length===1&&" + op + ".id===" + expected + "&&" + op + ".occurrence===" + id + "&&" + off + "?.checked===true";
                await("Untrusted live endpoint leaves pending operation offline", pending);
                String origin = fixture.getString("origin"), pin = fixture.getString("pin");
                String record = NativeState.prefs(target).getString("private_ca_record", null);
                assertNotNull(record);
                assertTrue(origin.equals(NativeState.prefs(target).getString("origin", null)));
                assertTrue(pin.equals(NativeState.prefs(target).getString("private_ca_pin", null)));
                if (phase.equals("rotate")) {
                    rotationDialog(fixture.getString("otherPin"), fixture.getString("otherPem"));
                    await("Explicit renewal replays pending operation under new trust", account() + "&&paired===true&&!offlineMode&&" + saved + "?.queue.length===0&&" + online + "?.getAttribute('aria-pressed')==='true'");
                    assertTrue(fixture.getString("otherPin").equals(NativeState.prefs(target).getString("private_ca_pin", null)));
                    assertFalse(record.equals(NativeState.prefs(target).getString("private_ca_record", null)));
                    assertTrue(origin.equals(NativeState.prefs(target).getString("origin", null)));
                } else {
                    if (!phase.equals("rejectRotated")) {
                        String key = phase.equals("rejectHostname") ? "hostname" : "expired";
                        rotationDialog(fixture.getString(key + "Pin"), fixture.getString(key + "Pem"));
                        rejected(origin, pin, record);
                    }
                    await("Rejected trust leaves exact operation unchanged", pending);
                    assertTrue(record.equals(NativeState.prefs(target).getString("private_ca_record", null)));
                }
            } else if (phase.equals("reconnect")) {
                assertTrue(fixture.getString("otherPin").equals(NativeState.prefs(target).getString("private_ca_pin", null)));
                await("Automatic sync and same account", account() + "&&paired===true&&!offlineMode&&" + saved + "?.queue.length===0&&!" + saved + ".needsRefresh&&" + saved + ".window.tasks.some(t=>t.id===" + id + "&&t.completed_at&&t.undo_grant)&&" + online + "?.getAttribute('aria-pressed')==='true'");
            } else if (phase.equals("pendingUndo") || phase.equals("persistUndo")) {
                if (phase.equals("pendingUndo")) {
                    await("Completed task with valid undo grant", account() + "&&offlineMode&&" + saved + "?.queue.length===0&&" + off + "?.checked===true&&!" + off + ".disabled");
                    assertEquals("true", evaluate("(()=>{" + off + ".click();return true})()"));
                }
                await("Pending undo remains local", account() + "&&offlineMode&&" + saved + "?.queue.length===1&&" + op + ".undo===true&&" + op + ".occurrence===" + id + "&&" + off + "?.checked===false");
                String value = evaluate(op + ".id");
                assertTrue(value != null && value.matches("\"[A-Za-z0-9_-]{16,128}\"") && !value.equals(new String(Files.readAllBytes(receipt.toPath()), StandardCharsets.UTF_8)));
                if (phase.equals("pendingUndo")) Files.write(undoReceipt.toPath(), value.getBytes(StandardCharsets.UTF_8));
                else assertEquals(new String(Files.readAllBytes(undoReceipt.toPath()), StandardCharsets.UTF_8), value);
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
