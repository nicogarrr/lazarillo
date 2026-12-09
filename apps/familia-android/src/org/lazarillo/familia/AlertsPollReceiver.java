package org.lazarillo.familia;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;

/**
 * Despierta el sondeo de avisos con la app cerrada. Dos entradas: la alarma
 * periódica (ACTION_POLL) y el arranque del móvil (BOOT_COMPLETED borra las
 * alarmas, así que ahí se rearma la cadena).
 *
 * Rearma SIEMPRE antes de sondear: un fallo de red no mata la cadena. Sin nube
 * configurada no hay nada que sondear y la cadena se cancela. El sondeo es el
 * refresh normal de FamilyStore, que publica lo nuevo con AlertsNotifier; la
 * línea base de avisos conocidos está persistida, así que un proceso nuevo sí
 * notifica lo que llegó mientras la app estaba cerrada.
 */
public final class AlertsPollReceiver extends BroadcastReceiver {
    public static final String ACTION_POLL = "org.lazarillo.familia.action.POLL_ALERTS";

    @Override public void onReceive(Context context, Intent intent) {
        Context app = context.getApplicationContext();
        FamilyStore store = FamilyStore.get(app);
        if (!store.isCloudConfigured()) {
            AlertsPollScheduler.cancel(app);
            return;
        }
        AlertsPollScheduler.scheduleNext(app);
        // BOOT_COMPLETED también sondea: recupera lo que llegó con el móvil apagado.
        final PendingResult pr = goAsync();
        new Handler(Looper.getMainLooper()).post(() -> store.refresh(() -> {
            try {
                pr.finish();
            } catch (RuntimeException ignored) {
                // El sistema ya la cerró: nada que hacer.
            }
        }));
    }
}
