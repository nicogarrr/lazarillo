package org.lazarillo.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.telecom.TelecomManager;

/**
 * Exact medication alarms (ReminderScheduler uses setAlarmClock). Kept in its
 * own receiver, exported=false: an alarm is an explicit PendingIntent from this
 * app, so no other app can inject a fake reminder broadcast.
 */
public final class MedicationAlarmReceiver extends BroadcastReceiver {
    public static final String ACTION_MEDICATION_ALARM = "org.lazarillo.os.ACTION_MEDICATION_ALARM";
    public static final String EXTRA_REMINDER_ID = "reminder_id";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !ACTION_MEDICATION_ALARM.equals(intent.getAction())) return;
        String id = intent.getStringExtra(EXTRA_REMINDER_ID);
        LazarilloStore.ReminderItem r = LazarilloStore.findReminder(context, id);
        if (r == null) {
            // Deleted in LazarilloOS Familia (or armed by an older build): never ring for it again.
            if (id != null) ReminderScheduler.cancel(context, id);
            return;
        }
        ReminderScheduler.onAlarmFired(context, r);
        if (r.isAlarm() && (isCallInProgress(context)
                || LazarilloStore.isMaintenanceModeActive(context))) {
            // Está al teléfono (o en WhatsApp): está despierta. Y con el modo
            // mantenimiento activo el técnico está usando el móvil: la alarma no
            // debe taparle la pantalla. La de hoy se salta y suena mañana.
            return;
        }
        Intent ui = new Intent(context, ReminderActivity.class)
                .putExtra(EXTRA_REMINDER_ID, id)
                .putExtra(ReminderActivity.EXTRA_LOUD_ALARM, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        context.startActivity(ui);
    }

    /** Llamada en curso (de teléfono o de WhatsApp): MODE_IN_COMMUNICATION la cubre. */
    private static boolean isCallInProgress(Context c) {
        if (LazarilloInCallService.currentCall() != null) return true;
        try {
            TelecomManager tm = c.getSystemService(TelecomManager.class);
            if (tm != null && tm.isInCall()) return true;
        } catch (RuntimeException ignored) {}
        AudioManager am = c.getSystemService(AudioManager.class);
        if (am == null) return false;
        int mode = am.getMode();
        return mode == AudioManager.MODE_IN_CALL || mode == AudioManager.MODE_IN_COMMUNICATION
                || mode == AudioManager.MODE_RINGTONE;
    }
}
