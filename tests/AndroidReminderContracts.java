package org.kidontrack.app;

/** SDK-free contract for the exact production reminder timing model. */
public final class AndroidReminderContracts {
    private static int checks;
    private static void check(boolean value, String label) {
        checks++;
        if (!value) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        long now = 1_800_000_000_000L, next = now + 300_000, expiry = now + 200_000;
        DaySnapshot s = DaySnapshot.read(1, 2, next, now, expiry, now);
        check(s != null, "valid summary");
        check(s.nextAlarmAt(now, 0, 0, 0) == now, "first reminder");
        check(s.shouldPost(now, 0, 0, 0), "initial post");
        check(s.mayOfferSnooze(now, 0, 0), "one action offered");
        check(s.snoozeAt(now) == now + 60_000, "one minute");
        check(s.snoozeAt(now + 140_000) == 0, "cannot cross expiry");
        check(s.snoozeAt(expiry) == 0, "expired");
        check(!s.mayOfferSnooze(now, next, 0), "no second action");
        check(!s.mayOfferSnooze(now, 0, next), "used action");
        check(s.nextAlarmAt(now, next, 0, 0) == 0, "no repeat by default");
        long due = now + 60_000;
        check(s.nextAlarmAt(now, next, next, due) == due, "pending snooze");
        check(!s.shouldPost(due - 1, next, next, due), "not due yet");
        check(s.shouldPost(due, next, next, due), "due");
        check(s.nextAlarmAt(due + 5000, next, next, due) == due + 5000, "late but valid");
        check(!s.shouldPost(due, next, next, 0), "consumed once");
        check(!s.shouldPost(due, next, next + 1, due), "wrong departure identity");
        check(s.nextAlarmAt(expiry, next, next, due) == 0, "late alarm expired");
        check(!s.shouldPost(expiry, next, next, due), "late delivery expired");
        DaySnapshot near = DaySnapshot.read(0, 1, now + 60_000, now, now + 600_000, now);
        check(near.snoozeAt(now) == 0, "cannot cross departure");
        DaySnapshot far = DaySnapshot.read(0, 1, now + 600_000, now, now + 100_000, now);
        check(far.nextAlarmAt(now, 0, 0, 0) == 0, "future reminder beyond boundary");
        check(!far.mayOfferSnooze(now, 0, 0), "no action outside lead");
        check(s.snoozeAt(now - 1) == 0, "clock moved before saved");
        System.out.println("Android reminder contracts: " + checks + " passed");
    }
}
