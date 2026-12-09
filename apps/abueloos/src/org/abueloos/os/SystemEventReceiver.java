package org.abueloos.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import java.util.Calendar;

/**
 * Starts AbueloCoreService on boot and opens the live Family Photo Frame when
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
            AbueloCoreService.start(context);
            ReminderScheduler.rescheduleAll(context);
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
}
