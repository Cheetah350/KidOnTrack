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
        if (prefs(context).getLong("next", 0) != snapshot.next) cancelReminder(context);
        prefs(context).edit().putInt("done", snapshot.done).putInt("total", snapshot.total)
                .putLong("next", snapshot.next).putLong("saved", snapshot.saved).putLong("valid_until", snapshot.validUntil)
                .putString("language", language.matches("[a-z]{2}") ? language : "").apply();
        DayWidget.refresh(context);
        reschedule(context);
    }

    static void clear(Context context) {
        prefs(context).edit().remove("done").remove("total").remove("next")
                .remove("saved").remove("valid_until").remove("language").remove("notified_for").apply();
        cancelReminder(context);
        context.getSystemService(AlarmManager.class).cancel(expiryIntent(context));
        DayWidget.refresh(context);
    }

    static void setReminders(Context context, boolean enabled) {
        prefs(context).edit().putBoolean("local_notifications", enabled).apply();
        if (enabled) reschedule(context);
        else cancelReminder(context);
    }

    static boolean remindersEnabled(Context context) {
        return prefs(context).getBoolean("local_notifications", false);
    }

    static boolean alreadyNotified(Context context, long departure) {
        return prefs(context).getLong("notified_for", 0) == departure;
    }

    static void recordNotification(Context context, long departure) {
        prefs(context).edit().putLong("notified_for", departure).apply();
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
        long when = snapshot == null || alreadyNotified(context, snapshot.next)
                ? 0 : snapshot.reminderAt(now);
        if (when > 0) alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, alarm);
    }
}
