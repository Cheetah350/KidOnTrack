package org.kidontrack.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import java.text.DateFormat;
import java.util.Date;

public class DayWidget extends AppWidgetProvider {
    static void refresh(Context context) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        for (int id : manager.getAppWidgetIds(new ComponentName(context, DayWidget.class))) {
            render(context, manager, id);
        }
    }

    @Override public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        for (int id : ids) render(context, manager, id);
    }

    private static void render(Context context, AppWidgetManager manager, int id) {
        long now = System.currentTimeMillis();
        DaySnapshot snapshot = NativeState.snapshot(context, now);
        RemoteViews view = new RemoteViews(context.getPackageName(), R.layout.day_widget);
        view.setTextViewText(R.id.widget_progress, snapshot == null ? "—"
                : context.getString(R.string.widget_progress, snapshot.done, snapshot.total));
        view.setTextViewText(R.id.widget_next, snapshot != null && snapshot.next > now
                ? DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date(snapshot.next)) : "");
        view.setOnClickPendingIntent(R.id.widget_root, PendingIntent.getActivity(context, 3,
                new Intent(context, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        manager.updateAppWidget(id, view);
    }
}
