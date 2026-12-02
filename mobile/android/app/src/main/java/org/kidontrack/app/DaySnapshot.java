package org.kidontrack.app;

final class DaySnapshot {
    static final long MAX_AGE = 86_400_000L;
    static final long REMINDER_LEAD = 300_000L;
    static final long SNOOZE_DELAY = 60_000L;

    final int done;
    final int total;
    final long next;
    final long saved;
    final long validUntil;

    private DaySnapshot(int done, int total, long next, long saved, long validUntil) {
        this.done = done;
        this.total = total;
        this.next = next;
        this.saved = saved;
        this.validUntil = validUntil;
    }

    static DaySnapshot read(long done, long total, long next, long saved, long validUntil, long now) {
        if (done < 0 || total < done || total > 5000 || next < 0
                || saved <= 0 || saved > now || validUntil <= now
                || validUntil - saved > MAX_AGE || next - saved > 2 * MAX_AGE) {
            return null;
        }
        return new DaySnapshot((int) done, (int) total, next, saved, validUntil);
    }

    boolean canNotify(long now) {
        return next > now && next - now <= REMINDER_LEAD
                && saved <= now && now < validUntil;
    }

    long reminderAt(long now) {
        long target = Math.max(now, next - REMINDER_LEAD);
        return saved <= now && next > now && target < validUntil ? target : 0;
    }

    long snoozeAt(long now) {
        if (!canNotify(now) || next - now <= SNOOZE_DELAY || validUntil - now <= SNOOZE_DELAY) return 0;
        return now + SNOOZE_DELAY;
    }

    long nextAlarmAt(long now, long notifiedFor, long snoozedFor, long pendingSnooze) {
        if (notifiedFor != next) return reminderAt(now);
        if (snoozedFor != next || pendingSnooze <= 0) return 0;
        long target = Math.max(now, pendingSnooze);
        return canNotify(target) ? target : 0;
    }

    boolean shouldPost(long now, long notifiedFor, long snoozedFor, long pendingSnooze) {
        return canNotify(now) && (notifiedFor != next ||
                (snoozedFor == next && pendingSnooze > 0 && pendingSnooze <= now));
    }

    boolean mayOfferSnooze(long now, long notifiedFor, long snoozedFor) {
        return notifiedFor != next && snoozedFor != next && snoozeAt(now) > 0;
    }
}
