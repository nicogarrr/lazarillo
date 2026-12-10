package org.lazarillo.os;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Log;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;
import org.lazarillo.os.alerts.AlertWebhook;

/**
 * Receptor NO exportado de la alarma del SOS (9 dic 2026). Si el mayor sale
 * de SosActivity antes de los 30 s, la alarma exacta lo despierta y el motor
 * procesa el SOS igual: el escalado ya no depende de que la pantalla siga
 * abierta. Deja una notificación local para volver a la pantalla.
 *
 * Honestidad: el motor sigue marcado SIMULADO. La notificación y los textos
 * lo dicen; si la familia configuró webhook/ntfy, el mensaje puede salir por
 * ese canal best-effort, pero no se promete entrega ni sustituye una llamada.
 */
public final class SosAlarmReceiver extends BroadcastReceiver {
    private static final String TAG = "SosAlarm";
    static final String CHANNEL_ID = "sos_aviso";
    private static final int NOTIFICATION_ID = 4302;

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !SosScheduler.ACTION_SOS_DEADLINE.equals(intent.getAction())) return;
        long deadline = LazarilloStore.sosDeadlineWallMs(context);
        if (deadline <= 0) return;
        long nowWall = System.currentTimeMillis();
        // Disparo anticipado (cambio de hora): se rearma el mismo deadline;
        // nunca se adelanta el SOS.
        if (nowWall + 1500 < deadline) {
            SosScheduler.schedule(context, deadline);
            return;
        }

        LazarilloStore.setSosDeadlineWallMs(context, 0L);
        if (!LazarilloStore.sosTriggered(context)) {
            try {
                long t = nowWall / 1000L;
                long mono = android.os.SystemClock.elapsedRealtime() / 1000L;
                AlertEngine.Event e = new AlertEngine.Event();
                e.source = "sos";
                e.type = "pulsado";
                e.tag = AlertCenter.sosTag(context);
                e.evidenceT = t;
                // No hubo un toque deliberado: el motor conserva su pauta
                // normal (confirmación en pantalla y luego familia).
                e.confirmadoPorMayor = false;
                AlertCenter.procesar(context, e, t, mono, AlertCenter.bootCount(context));
                AlertCenter.tick(context, t, mono);
                LazarilloStore.setSosTriggered(context, true);
            } catch (RuntimeException ex) {
                // Sin motor no se pierde la pantalla: la notificación abre
                // SosActivity, que reintenta el aviso.
                Log.e(TAG, "no se pudo procesar el SOS en segundo plano", ex);
            }
        }
        notify(context);
    }

    private void notify(Context context) {
        try {
            NotificationManager nm =
                    (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            NotificationChannel channel = new NotificationChannel(CHANNEL_ID,
                    "Aviso de ayuda (SOS)", NotificationManager.IMPORTANCE_HIGH);
            channel.setDescription("Aviso local del botón AYUDA del móvil del mayor");
            nm.createNotificationChannel(channel);

            Intent open = new Intent(context, SosActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent pi = PendingIntent.getActivity(context, 4303, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            String texto = AlertWebhook.configured(context)
                    ? "El plazo de confirmación terminó. Aviso de PRUEBA: si el canal "
                        + "configurado responde, la familia puede verlo; no se garantiza. "
                        + "Llama a tu familia o al 112."
                    : "El plazo de confirmación terminó. Esto es una PRUEBA: "
                        + "no se avisa a nadie; llama a tu familia o al 112.";
            Notification n = new Notification.Builder(context, CHANNEL_ID)
                    .setSmallIcon(android.R.drawable.ic_dialog_alert)
                    .setContentTitle("AYUDA: el aviso sigue abierto")
                    .setContentText(texto)
                    .setStyle(new Notification.BigTextStyle().bigText(texto))
                    .setCategory(Notification.CATEGORY_ALARM)
                    .setContentIntent(pi)
                    .setAutoCancel(true)
                    .build();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                    && context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                return; // sin permiso no se lanza; el aviso ya quedó registrado
            }
            nm.notify(NOTIFICATION_ID, n);
        } catch (RuntimeException e) {
            Log.w(TAG, "sin notificación local del SOS", e);
        }
    }
}
