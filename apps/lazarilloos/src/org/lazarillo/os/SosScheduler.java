package org.lazarillo.os;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.util.Log;

/**
 * Alarma exacta del SOS (9 dic 2026): el ticker de SosActivity se cancelaba
 * en onPause y, si el mayor salía de la pantalla antes de los 30 s, el SOS
 * no se disparaba nunca. El deadline se persiste en LazarilloStore y esta
 * alarma (RTC_WAKEUP) despierta a SosAlarmReceiver aunque la activity no
 * esté. La hora de la alarma es de pared; la UI sigue contando con
 * elapsedRealtime dentro de la sesión.
 */
final class SosScheduler {
    static final String ACTION_SOS_DEADLINE = "org.lazarillo.os.SOS_DEADLINE";
    private static final String TAG = "SosScheduler";
    private static final int REQUEST_CODE = 4301;
    private static final int FLAGS = PendingIntent.FLAG_UPDATE_CURRENT
            | PendingIntent.FLAG_IMMUTABLE;

    private SosScheduler() {}

    private static PendingIntent pendingIntent(Context c) {
        Intent i = new Intent(c, SosAlarmReceiver.class).setAction(ACTION_SOS_DEADLINE);
        return PendingIntent.getBroadcast(c, REQUEST_CODE, i, FLAGS);
    }

    /** Persiste el deadline y arma la alarma exacta (mejor esfuerzo si el sistema la limita). */
    static synchronized void schedule(Context c, long deadlineWallMs) {
        if (deadlineWallMs <= 0) {
            cancel(c);
            return;
        }
        LazarilloStore.setSosDeadlineWallMs(c, deadlineWallMs);
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        PendingIntent pi = pendingIntent(c);
        try {
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, deadlineWallMs, pi);
        } catch (RuntimeException exactDenied) {
            // Sin permiso de alarmas exactas (o soporte limitado): se usa la
            // variante inexacta (puede retrasarse, nunca se pierde).
            try {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, deadlineWallMs, pi);
            } catch (RuntimeException e) {
                Log.w(TAG, "no se pudo armar la alarma del SOS", e);
            }
        }
    }

    /** Cancela alarma y deadline (decisión, cancelación o SOS ya procesado). */
    static synchronized void cancel(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am != null) {
            try {
                am.cancel(pendingIntent(c));
            } catch (RuntimeException ignored) {}
        }
        LazarilloStore.setSosDeadlineWallMs(c, 0L);
    }

    /** Deadline persistido (0 = ninguno). */
    static long deadlineWallMs(Context c) {
        return LazarilloStore.sosDeadlineWallMs(c);
    }

    /** Tras un reinicio del móvil las alarmas RTC se pierden: se rearma el SOS pendiente. */
    static synchronized void rescheduleIfPending(Context c) {
        long deadline = LazarilloStore.sosDeadlineWallMs(c);
        if (deadline > 0L && !LazarilloStore.sosTriggered(c)) schedule(c, deadline);
    }

    /** true si el sistema puede programar alarmas exactas (API 31+). */
    static boolean canScheduleExact(Context c) {
        if (Build.VERSION.SDK_INT < 31) return true;
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        return am != null && am.canScheduleExactAlarms();
    }
}
