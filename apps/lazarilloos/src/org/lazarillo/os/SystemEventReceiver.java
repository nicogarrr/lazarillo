package org.lazarillo.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.telecom.TelecomManager;

import java.util.Calendar;

/**
 * Starts LazarilloCoreService on boot and opens the live Family Photo Frame when
 * plugged into the bedside charger during daytime. Medication alarms live in
 * their own non-exported receiver (MedicationAlarmReceiver).
 */
public final class SystemEventReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) return;
        String action = intent.getAction();

        if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            LazarilloCoreService.start(context);
            ReminderScheduler.rescheduleAll(context);
            // Las alarmas RTC no sobreviven al apagado: si había un SOS
            // pendiente, se rearma para que su receptor lo procese.
            SosScheduler.rescheduleIfPending(context);
            // Agenda: rearmar la única alarma exacta (sin flag, cancela).
            AgendaScheduler.reschedule(context);
        } else if (Intent.ACTION_TIME_CHANGED.equals(action)
                || Intent.ACTION_TIMEZONE_CHANGED.equals(action)) {
            // Cambió la hora o la zona: los avisos dependen del reloj de
            // pared (§6.1); rearmar sin repetir los ya dados (acks locales).
            AgendaScheduler.reschedule(context);
            ReminderScheduler.rescheduleAll(context);
        } else if (ReturnHome.ACTION_RETURN_HOME.equals(action)) {
            ReturnHome.onDelayElapsed(context);
        } else if (Intent.ACTION_POWER_CONNECTED.equals(action)) {
            // Daytime bedside charging photo frame (08:30 to 22:00 only, never disturbs sleep)
            int hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
            if (hour >= 9 && hour < 22) {
                Intent frame = new Intent(context, PhotosActivity.class)
                        .putExtra(PhotosActivity.EXTRA_SLIDESHOW, true)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    context.startActivity(frame);
                } catch (RuntimeException ignored) {}
            }
        }
    }

    /** A phone call (Telecom) or any app holding call audio, such as a WhatsApp call. */
    @SuppressWarnings("MissingPermission")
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
