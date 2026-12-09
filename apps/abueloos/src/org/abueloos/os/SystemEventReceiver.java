package org.abueloos.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import java.util.Calendar;

/**
 * Starts AbueloCoreService on boot, triggers exact medication alarms,
 * and opens the live Family Photo Frame when plugged into the bedside charger during daytime.
 */
public final class SystemEventReceiver extends BroadcastReceiver {
    public static final String ACTION_MEDICATION_ALARM = "org.abueloos.os.ACTION_MEDICATION_ALARM";
    public static final String EXTRA_REMINDER_ID = "reminder_id";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) return;
        String action = intent.getAction();

        if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            AbueloCoreService.start(context);
            ReminderScheduler.rescheduleAll(context);
        } else if (ACTION_MEDICATION_ALARM.equals(action)) {
            String id = intent.getStringExtra(EXTRA_REMINDER_ID);
            AbueloStore.ReminderItem r = AbueloStore.findReminder(context, id);
            if (r == null) {
                // Deleted in AbueloOS Familia (or armed by an older build): never ring for it again.
                if (id != null) ReminderScheduler.cancel(context, id);
                return;
            }
            ReminderScheduler.onAlarmFired(context, r);
            Intent ui = new Intent(context, ReminderActivity.class)
                    .putExtra(EXTRA_REMINDER_ID, id)
                    .putExtra(ReminderActivity.EXTRA_LOUD_ALARM, true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            context.startActivity(ui);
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
