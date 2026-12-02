package org.kidontrack.app;

import static org.junit.Assert.*;

import java.net.URI;
import org.junit.Test;

public class MobileStateTest {
    private static final long NOW = 1_800_000_000_000L;

    @Test public void acceptsOnlyHttpsRootAndExactPairingFragment() {
        String token = "A".repeat(43);
        assertEquals("https://test.example/#pair=" + token,
                PrivateOrigin.invitation(" HTTPS://TEST.example:443/#pair=" + token + " ").toString());
        assertEquals("https://test.example:8443/", PrivateOrigin.invitation("https://test.example:8443").toString());
        for (String invalid : new String[]{"http://test.example/", "https://name@test.example/",
                "https://test.example:0/", "https://test.example:65536/", "https://test.example/a",
                "https://test.example/?pair=" + token, "https://test.example/#pair=wrong",
                "https://test.example/#pair=" + token + "%0a", "https://test.example/#settings"}) {
            assertThrows(invalid, IllegalArgumentException.class, () -> PrivateOrigin.invitation(invalid));
        }
    }

    @Test public void associationProbeNeverContainsInvitation() {
        URI invitation = PrivateOrigin.invitation("https://test.example:8443/#pair=" + "A".repeat(43));
        URI health = PrivateOrigin.health(invitation);
        assertEquals("https://test.example:8443/api/health", health.toString());
        assertNull(health.getRawFragment());
        assertNull(health.getRawQuery());
    }

    @Test public void discoveryHintsArePrivateAndNeverInvitations() {
        assertEquals("https://192.168.20.2:8443",PrivateOrigin.discoveryHint("https://192.168.20.2:8443","192.168.20.2",8443));
        assertEquals("https://family.home.arpa",PrivateOrigin.discoveryHint("https://family.home.arpa","10.0.0.2",443));
        assertNull(PrivateOrigin.discoveryHint("https://192.168.20.3","192.168.20.2",443));
        assertNull(PrivateOrigin.discoveryHint("https://192.168.20.2","192.168.20.2",8443));
        assertNull(PrivateOrigin.discoveryHint("https://example.com","192.168.20.2",443));
        assertNull(PrivateOrigin.discoveryHint("https://192.168.20.2/#pair="+"A".repeat(43),"192.168.20.2",443));
        assertNull(PrivateOrigin.discoveryHint("https://family.local","8.8.8.8",443));
        assertNull(PrivateOrigin.discoveryHint("https://family.local","127.0.0.1",443));
    }

    @Test public void navigationOriginIncludesTheEffectivePort() {
        assertEquals("https://test.example:8443",
                PrivateOrigin.from(URI.create("https://TEST.example:8443/path?q=1#today")));
        assertNotEquals("https://test.example",
                PrivateOrigin.from(URI.create("https://test.example:8443/")));
    }

    @Test public void staleAndMalformedSnapshotsAreDiscarded() {
        assertNull(DaySnapshot.read(1, 2, 0, NOW - DaySnapshot.MAX_AGE, NOW, NOW));
        assertNull(DaySnapshot.read(1, 2, 0, NOW + 1, NOW + 1000, NOW));
        assertNull(DaySnapshot.read(3, 2, 0, NOW, NOW + 1000, NOW));
        assertNull(DaySnapshot.read(1, 5001, 0, NOW, NOW + 1000, NOW));
        assertNull(DaySnapshot.read(1, 2, NOW + 2 * DaySnapshot.MAX_AGE + 1, NOW, NOW + 1000, NOW));
        assertNotNull(DaySnapshot.read(1, 2, 0, NOW, NOW + 1000, NOW));
    }

    @Test public void civilBoundaryExpiresSummaryAndReminders() {
        long expiry = NOW + 200_000;
        assertNull(DaySnapshot.read(1, 2, 0, NOW, 0, NOW));
        assertNull(DaySnapshot.read(1, 2, 0, NOW, NOW + DaySnapshot.MAX_AGE + 1, NOW));
        assertNull(DaySnapshot.read(1, 2, 0, NOW, expiry, expiry));
        DaySnapshot before = DaySnapshot.read(1, 2, NOW + 600_000, NOW, expiry, NOW);
        assertNotNull(before);
        assertEquals(0, before.reminderAt(NOW));
        assertFalse(before.canNotify(NOW + 300_000));
        DaySnapshot imminent = DaySnapshot.read(1, 2, NOW + 350_000, NOW, expiry, NOW);
        assertEquals(NOW + 50_000, imminent.reminderAt(NOW));
        assertTrue(imminent.canNotify(NOW + 50_000));
        assertFalse(imminent.canNotify(expiry));
    }

    @Test public void oneShotSnoozeNeverOutlivesDepartureOrSummary() {
        long next = NOW + 300_000;
        DaySnapshot snapshot = DaySnapshot.read(1, 2, next, NOW, NOW + 200_000, NOW);
        assertEquals(NOW + 60_000, snapshot.snoozeAt(NOW));
        assertEquals(0, snapshot.snoozeAt(NOW + 140_000));
        assertTrue(snapshot.mayOfferSnooze(NOW, 0, 0));
        assertFalse(snapshot.mayOfferSnooze(NOW, next, 0));
        assertEquals(0, snapshot.nextAlarmAt(NOW, next, 0, 0));
        assertEquals(NOW + 60_000, snapshot.nextAlarmAt(NOW, next, next, NOW + 60_000));
        assertFalse(snapshot.shouldPost(NOW + 59_999, next, next, NOW + 60_000));
        assertTrue(snapshot.shouldPost(NOW + 60_000, next, next, NOW + 60_000));
        assertFalse(snapshot.shouldPost(NOW + 60_000, next, next, 0));
        assertFalse(snapshot.shouldPost(NOW + 200_000, next, next, NOW + 60_000));
        assertEquals(0, snapshot.nextAlarmAt(NOW + 200_000, next, next, NOW + 60_000));
    }

    @Test public void delayedAlarmsExpireAndLongRangeAlarmsNeedFreshData() {
        long departure = NOW + 600_000;
        DaySnapshot snapshot = DaySnapshot.read(1, 2, departure, NOW, NOW + DaySnapshot.MAX_AGE, NOW);
        assertEquals(NOW + 300_000, snapshot.reminderAt(NOW));
        assertEquals(NOW + 330_000, snapshot.reminderAt(NOW + 330_000));
        assertFalse(snapshot.canNotify(NOW + 299_999));
        assertTrue(snapshot.canNotify(NOW + 300_000));
        assertFalse(snapshot.canNotify(departure));
        assertEquals(0, snapshot.reminderAt(departure));
        DaySnapshot distant = DaySnapshot.read(1, 2, NOW + 2 * DaySnapshot.MAX_AGE, NOW, NOW + DaySnapshot.MAX_AGE, NOW);
        assertEquals(0, distant.reminderAt(NOW));
    }
}
