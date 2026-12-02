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
        DaySnapshot snapshot = NativeState.snapshot(context, now);
        if (snapshot == null || !snapshot.canNotify(now)
                || NativeState.alreadyNotified(context, snapshot.next)) return;

        NotificationManager manager = context.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel("kot",
                context.getString(R.string.app_name), NotificationManager.IMPORTANCE_DEFAULT));
        PendingIntent open = PendingIntent.getActivity(context, 2,
                new Intent(context, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        manager.notify(NOTIFICATION_ID, new Notification.Builder(context, "kot")
                .setSmallIcon(R.drawable.reminder_icon)
                .setContentTitle(context.getString(R.string.app_name))
                .setContentText(NativeState.reminderText(context))
                .setContentIntent(open)
                .setVisibility(Notification.VISIBILITY_PRIVATE)
                .setAutoCancel(true)
                .build());
        NativeState.recordNotification(context, snapshot.next);
    }

    static boolean canPost(Context context) {
        return Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(
                Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
    }
}
