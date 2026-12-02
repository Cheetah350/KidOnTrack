package org.kidontrack.app;

final class DaySnapshot {
    static final long MAX_AGE = 86_400_000L;
    static final long REMINDER_LEAD = 300_000L;

    final int done;
    final int total;
    final long next;
    final long saved;

    private DaySnapshot(int done, int total, long next, long saved) {
        this.done = done;
        this.total = total;
        this.next = next;
        this.saved = saved;
    }

    static DaySnapshot read(long done, long total, long next, long saved, long now) {
        if (done < 0 || total < done || total > 5000 || next < 0
                || saved <= 0 || saved > now || now - saved >= MAX_AGE
                || next > saved + 2 * MAX_AGE) {
            return null;
        }
        return new DaySnapshot((int) done, (int) total, next, saved);
    }

    boolean canNotify(long now) {
        return next > now && next - now <= REMINDER_LEAD
                && saved <= now && now - saved < MAX_AGE;
    }

    long reminderAt(long now) {
        long target = Math.max(now, next - REMINDER_LEAD);
        return next > now && target - saved < MAX_AGE ? target : 0;
    }
}
