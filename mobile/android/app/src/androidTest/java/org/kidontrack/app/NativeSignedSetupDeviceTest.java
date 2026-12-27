package org.kidontrack.app;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import androidx.test.platform.app.InstrumentationRegistry;
import junit.framework.TestCase;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Iterator;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.stream.Stream;

/** Real Android platform, APK assets and app-private storage; synthetic CI only. */
public final class NativeSignedSetupDeviceTest extends TestCase {
    private static Context fixtureContext() {
        assertEquals("1", InstrumentationRegistry.getArguments().getString("kotSynthetic"));
        assertTrue("Signed fixture required", BuildConfig.KOT_SIGNED_SHELL);
        Context target = InstrumentationRegistry.getInstrumentation().getTargetContext();
        assertFalse("Refuse to exercise an associated profile", NativeState.prefs(target).contains("origin"));
        return target;
    }

    private static boolean hasSetupField(View view) {
        if (view instanceof EditText) return view.isEnabled();
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)view;
            for (int i=0; i<group.getChildCount(); i++) if (hasSetupField(group.getChildAt(i))) return true;
        }
        return false;
    }

    public void testFreshSignedSetup() {
        Context target = fixtureContext();
        Instrumentation instrumentation = InstrumentationRegistry.getInstrumentation();
        assertTrue("Fresh profile required", NativeState.prefs(target).getAll().isEmpty());
        Activity activity = instrumentation.startActivitySync(new Intent(target, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            instrumentation.waitForIdleSync();
            AtomicBoolean setup = new AtomicBoolean(false);
            AtomicBoolean camera = new AtomicBoolean(false), paste = new AtomicBoolean(false),
                    manual = new AtomicBoolean(false);
            instrumentation.runOnMainSync(() -> {
                setup.set(hasSetupField(activity.findViewById(android.R.id.content)));
                View scanCode = activity.findViewById(R.id.scan_code);
                View pasteCode = activity.findViewById(R.id.paste_code);
                View certificate = activity.findViewById(R.id.manual_ca);
                camera.set(scanCode != null && scanCode.isEnabled());
                paste.set(pasteCode != null && pasteCode.isEnabled());
                manual.set(certificate != null && certificate.isEnabled());
            });
            assertTrue("Actual setup view must expose the invitation field", setup.get());
            assertTrue("Scan button is available", camera.get());
            assertTrue("Paste button is available", paste.get());
            assertTrue("Manual certificate is available", manual.get());
            assertTrue(NativeState.prefs(target).getBoolean("native_shell_profile", false));
            assertFalse(NativeState.prefs(target).contains("origin"));
        } finally {
            instrumentation.runOnMainSync(activity::finish);
            instrumentation.waitForIdleSync();
        }
    }

    private static String selection(Path root) throws IOException {
        String marker = new String(Files.readAllBytes(root.resolve("active")), StandardCharsets.US_ASCII);
        assertTrue(marker.matches(BuildConfig.KOT_SHELL_BUNDLE + "-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\\n"));
        return marker.substring(0, marker.length()-1);
    }

    public void testSignedLoaderRecovery() throws Exception {
        Context target = fixtureContext();
        // Isolate destructive fault injection from the actual profile/store.
        Path scratch = Files.createTempDirectory(target.getCacheDir().toPath(), "kot-ci-shell-");
        try {
            File noBackup = Files.createDirectory(scratch.resolve("private")).toFile();
            File cache = Files.createDirectory(scratch.resolve("cache")).toFile();
            Context isolated = new ContextWrapper(target) {
                @Override public File getNoBackupFilesDir() { return noBackup; }
                @Override public File getCacheDir() { return cache; }
            };
            Path root = noBackup.toPath().resolve("verified-shell");
            VerifiedShellStore.LoadedShell first = NativeShellWeb.load(isolated);
            assertEquals(BuildConfig.KOT_SHELL_BUNDLE, first.bundleId());
            byte[] worker = first.readWorker(), document = first.readAsset("/");
            assertTrue(worker.length > 0 && document.length > 0);
            String generation = selection(root);
            Files.delete(root.resolve("active"));
            VerifiedShellStore.LoadedShell recovered = NativeShellWeb.load(isolated);
            assertEquals(generation, selection(root));
            assertTrue(Arrays.equals(worker, recovered.readWorker()));
            Path damaged = root.resolve(generation).resolve("worker.js");
            byte[] bad = "synthetic-corruption\n".getBytes(StandardCharsets.US_ASCII);
            Files.write(damaged, bad);
            try {
                recovered.readWorker();
                fail("Corrupt worker was accepted");
            } catch (IOException expected) { /* fail closed */ }
            VerifiedShellStore.LoadedShell repaired = NativeShellWeb.load(isolated);
            assertFalse(generation.equals(selection(root)));
            assertEquals(BuildConfig.KOT_SHELL_BUNDLE, repaired.bundleId());
            assertTrue(Arrays.equals(worker, repaired.readWorker()));
            assertTrue(Arrays.equals(document, repaired.readAsset("/")));
            assertTrue(Arrays.equals(bad, Files.readAllBytes(damaged)));
        } finally {
            try (Stream<Path> paths = Files.walk(scratch)) {
                Iterator<Path> reversed = paths.sorted(Comparator.reverseOrder()).iterator();
                while (reversed.hasNext()) Files.deleteIfExists(reversed.next());
            }
        }
    }
}
