package org.kidontrack.app;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

public class ReminderReceiver extends BroadcastReceiver {
    static final int NOTIFICATION_ID = 1;

    @Override public void onReceive(Context context, Intent intent) {
        if (NativeState.EXPIRE.equals(intent.getAction())) {
            NativeState.refreshAfterResume(context);
            return;
        }
        if (!NativeState.remindersEnabled(context) || !canPost(context)) return;
        long now = System.currentTimeMillis();
        if (NativeState.SNOOZE.equals(intent.getAction())) {
            NativeState.requestSnooze(context, intent.getStringExtra("token"), now);
            return;
        }
        DaySnapshot snapshot = NativeState.snapshot(context, now);
        if (snapshot == null || !NativeState.shouldPost(context, snapshot, now)) return;

        NotificationManager manager = context.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel("kot",
                context.getString(R.string.app_name), NotificationManager.IMPORTANCE_DEFAULT));
        PendingIntent open = PendingIntent.getActivity(context, 2,
                new Intent(context, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        String token = NativeState.offerSnooze(context, snapshot, now);
        Notification.Builder builder = new Notification.Builder(context, "kot")
                .setSmallIcon(R.drawable.reminder_icon)
                .setContentTitle(context.getString(R.string.app_name))
                .setContentText(NativeState.reminderText(context))
                .setContentIntent(open)
                .setVisibility(Notification.VISIBILITY_PRIVATE)
                .setAutoCancel(true);
        if (!token.isEmpty()) {
            PendingIntent snooze = PendingIntent.getBroadcast(context, 5,
                    new Intent(context, ReminderReceiver.class).setAction(NativeState.SNOOZE).putExtra("token", token),
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_CANCEL_CURRENT);
            builder.addAction(new Notification.Action.Builder(R.drawable.reminder_icon,
                    NativeState.snoozeText(context), snooze).build());
        }
        try {
            manager.notify(NOTIFICATION_ID, builder.build());
            NativeState.recordNotification(context, snapshot.next, token);
        } catch (SecurityException ignored) {
            // Notification permission can be revoked between checking and posting.
        }
    }

    static boolean canPost(Context context) {
        return Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(
                Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
    }
}
