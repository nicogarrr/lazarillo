package org.lazarillo.familia;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;

/**
 * Sondeo de avisos con la app CERRADA (fallo real, segunda pasada de revisión):
 * hasta ahora solo sondeaba el autoRefresh de MainActivity con la pantalla
 * viva (60 s), así que un aviso del móvil del mayor NO llegaba a la familia
 * con la app cerrada o el proceso muerto.
 *
 * Sin FCM ni dependencias (la app compila solo contra el SDK): una alarma de
 * AlarmManager despierta el proceso cada INTERVAL_MS y el receiver hace el
 * refresh normal; AlertsNotifier publica lo nuevo. Honesto: setAndAllowWhileIdle
 * es INEXACTA a propósito (sin permiso de alarmas exactas y amable con la
 * batería) y Doze puede retrasarla: son minutos, no tiempo real. El canal real
 * de emergencia sigue siendo la llamada del mayor y los avisos llevan la marca
 * [Lazarillo SIMULADO] mientras el canal real no esté autorizado.
 */
final class AlertsPollScheduler {
    /** Cadencia del sondeo con la app cerrada. Fijada a propósito: el test la clava. */
    static final long INTERVAL_MS = 5 * 60_000L;
    private static final int REQUEST_CODE = 6101;

    private AlertsPollScheduler() {}

    /** Arma la próxima alarma; idempotente (reemplaza a la anterior). */
    static void scheduleNext(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP,
                SystemClock.elapsedRealtime() + INTERVAL_MS, pending(c));
    }

    /** Cancela la cadena (nube desconectada). */
    static void cancel(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        am.cancel(pending(c));
    }

    private static PendingIntent pending(Context c) {
        Intent i = new Intent(c, AlertsPollReceiver.class);
        i.setAction(AlertsPollReceiver.ACTION_POLL);
        i.setPackage(c.getPackageName());
        return PendingIntent.getBroadcast(c, REQUEST_CODE, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
