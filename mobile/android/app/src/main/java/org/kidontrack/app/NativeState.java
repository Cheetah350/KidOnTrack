package org.kidontrack.app;

import android.app.AlarmManager;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import java.util.Locale;

final class NativeState {
    private NativeState() {}

    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("kot", Context.MODE_PRIVATE);
    }

    static DaySnapshot snapshot(Context context, long now) {
        SharedPreferences store = prefs(context);
        return DaySnapshot.read(store.getInt("done", 0), store.getInt("total", 0),
                store.getLong("next", 0), store.getLong("saved", 0), store.getLong("valid_until", 0), now);
    }

    static void save(Context context, DaySnapshot snapshot, String language) {
        SharedPreferences store = prefs(context);
        SharedPreferences.Editor editor = store.edit();
        if (store.getLong("next", 0) != snapshot.next) {
            cancelReminder(context);
            editor.remove("notified_for").remove("snoozed_for").remove("snooze_at").remove("snooze_token");
        }
        editor.putInt("done", snapshot.done).putInt("total", snapshot.total)
                .putLong("next", snapshot.next).putLong("saved", snapshot.saved).putLong("valid_until", snapshot.validUntil)
                .putString("language", language.matches("[a-z]{2}") ? language : "").apply();
        DayWidget.refresh(context);
        reschedule(context);
    }

    static void clear(Context context) {
        prefs(context).edit().remove("done").remove("total").remove("next")
                .remove("saved").remove("valid_until").remove("language").remove("notified_for")
                .remove("snoozed_for").remove("snooze_at").remove("snooze_token").apply();
        cancelReminder(context);
        context.getSystemService(AlarmManager.class).cancel(expiryIntent(context));
        DayWidget.refresh(context);
    }

    static void setReminders(Context context, boolean enabled) {
        prefs(context).edit().putBoolean("local_notifications", enabled).apply();
        if (enabled) reschedule(context);
        else {
            prefs(context).edit().remove("snooze_at").remove("snooze_token").apply();
            cancelReminder(context);
        }
    }

    static boolean remindersEnabled(Context context) {
        return prefs(context).getBoolean("local_notifications", false);
    }

    static final String SNOOZE = "org.kidontrack.app.SNOOZE_DEPARTURE";

    static boolean shouldPost(Context context, DaySnapshot snapshot, long now) {
        SharedPreferences store = prefs(context);
        return snapshot.shouldPost(now, store.getLong("notified_for", 0),
                store.getLong("snoozed_for", 0), store.getLong("snooze_at", 0));
    }

    static String offerSnooze(Context context, DaySnapshot snapshot, long now) {
        SharedPreferences store = prefs(context);
        return snapshot.mayOfferSnooze(now, store.getLong("notified_for", 0),
                store.getLong("snoozed_for", 0)) ? java.util.UUID.randomUUID().toString() : "";
    }

    static void recordNotification(Context context, long departure, String token) {
        SharedPreferences.Editor editor = prefs(context).edit().putLong("notified_for", departure).remove("snooze_at");
        if (token.isEmpty()) editor.remove("snooze_token");
        else editor.putString("snooze_token", token);
        editor.apply();
    }

    static void requestSnooze(Context context, String token, long now) {
        if (!remindersEnabled(context) || token == null || token.isEmpty()) return;
        SharedPreferences store = prefs(context);
        DaySnapshot snapshot = snapshot(context, now);
        if (snapshot == null || store.getLong("notified_for", 0) != snapshot.next
                || store.getLong("snoozed_for", 0) == snapshot.next
                || !token.equals(store.getString("snooze_token", ""))) return;
        long when = snapshot.snoozeAt(now);
        if (when <= 0) return;
        // A notification action is device-only and one-shot. Persist its
        // intent before cancelling the delivered notification or setting alarms.
        if (!store.edit().putLong("snoozed_for", snapshot.next).putLong("snooze_at", when)
                .remove("snooze_token").commit()) return;
        cancelReminder(context);
        reschedule(context);
    }

    static String snoozeText(Context context) {
        String language = prefs(context).getString("language", "");
        if (language.isEmpty()) language = context.getResources().getConfiguration().getLocales().get(0).getLanguage();
        switch (language) {
            case "fr": return "Dans 1 min";
            case "nl": return "Over 1 min";
            case "de": return "In 1 Min.";
            default: return "In 1 min";
        }
    }

    static String reminderText(Context context) {
        String language = prefs(context).getString("language", "");
        if (language.isEmpty()) return context.getString(R.string.departure_reminder);
        Configuration configuration = new Configuration(context.getResources().getConfiguration());
        configuration.setLocale(Locale.forLanguageTag(language));
        return context.createConfigurationContext(configuration).getString(R.string.departure_reminder);
    }

    private static PendingIntent alarmIntent(Context context) {
        return PendingIntent.getBroadcast(context, 1, new Intent(context, ReminderReceiver.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static void cancelReminder(Context context) {
        context.getSystemService(AlarmManager.class).cancel(alarmIntent(context));
        context.getSystemService(NotificationManager.class).cancel(ReminderReceiver.NOTIFICATION_ID);
    }

    static final String EXPIRE = "org.kidontrack.app.EXPIRE_SUMMARY";

    private static PendingIntent expiryIntent(Context context) {
        return PendingIntent.getBroadcast(context, 4,
                new Intent(context, ReminderReceiver.class).setAction(EXPIRE),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    static void refreshAfterResume(Context context) {
        if (snapshot(context, System.currentTimeMillis()) == null) {
            clear(context);
            return;
        }
        DayWidget.refresh(context);
        reschedule(context);
    }

    private static void reschedule(Context context) {
        AlarmManager alarms = context.getSystemService(AlarmManager.class);
        PendingIntent alarm = alarmIntent(context);
        alarms.cancel(alarm);
        PendingIntent expiry = expiryIntent(context);
        alarms.cancel(expiry);
        long now = System.currentTimeMillis();
        DaySnapshot snapshot = snapshot(context, now);
        if (snapshot != null)
            alarms.setAndAllowWhileIdle(AlarmManager.RTC, snapshot.validUntil, expiry);
        if (!remindersEnabled(context)) return;
        SharedPreferences store = prefs(context);
        long when = snapshot == null ? 0 : snapshot.nextAlarmAt(now, store.getLong("notified_for", 0),
                store.getLong("snoozed_for", 0), store.getLong("snooze_at", 0));
        if (when > 0) alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, alarm);
    }
}
