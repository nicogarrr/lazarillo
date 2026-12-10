package org.lazarillo.familia;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

import java.util.List;

/**
 * Aviso local cuando un refresh trae avisos NUEVOS del móvil del mayor (elder_alert_messages).
 * Sin FCM ni dependencias: canal "Avisos" y una notificación que abre la pestaña Avisos.
 * En la primera carga no se avisa: solo lo que llega después de conocer la lista.
 */
final class AlertsNotifier {
    static final String CHANNEL_ID = "avisos";
    private static final int NOTIFICATION_ID = 6001;

    private AlertsNotifier() {}

    static void ensureChannel(Context c) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel channel = new NotificationChannel(CHANNEL_ID, "Avisos",
                NotificationManager.IMPORTANCE_DEFAULT);
        channel.setDescription("Avisos del móvil del mayor: escudo anti-estafa, SOS, pulsera y bienestar.");
        nm.createNotificationChannel(channel);
    }

    /** Publica un resumen de los avisos nuevos; sin permiso en Android 13+ no hace nada. */
    static void notifyNewAlerts(Context c, List<AlertsCore.AlertMsg> alerts) {
        if (alerts == null || alerts.isEmpty()) return;
        if (Build.VERSION.SDK_INT >= 33
                && c.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        ensureChannel(c);

        String title = alerts.size() == 1
                ? "Nuevo aviso"
                : alerts.size() + " avisos nuevos";
        StringBuilder all = new StringBuilder();
        for (int i = 0; i < alerts.size(); i++) {
            if (i > 0) all.append('\n');
            all.append(alerts.get(i).texto);
        }
        String first = alerts.get(0).texto;

        Intent open = new Intent(c, MainActivity.class);
        open.putExtra("tab", MainActivity.TAB_ALERTS);
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pending = PendingIntent.getActivity(c, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Notification notification = new Notification.Builder(c, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_bell)
                .setContentTitle(title)
                .setContentText(first)
                .setStyle(new Notification.BigTextStyle().bigText(all.toString()))
                .setContentIntent(pending)
                .setAutoCancel(true)
                .setCategory(Notification.CATEGORY_EVENT)
                .build();
        try {
            nm.notify(NOTIFICATION_ID, notification);
        } catch (SecurityException ignored) {
            // El permiso se retiró entre la comprobación y el notify.
        }
    }
}
