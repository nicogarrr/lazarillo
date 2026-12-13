package org.lazarillo.os;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Schedules exact wake-up medication alarms (AlarmManager.setAlarmClock) AND detects
 * contextual post-call windows (-30 min to +90 min) so we remind gently without startling.
 */
public final class ReminderScheduler {
    private static final String TAG = "LazarilloReminders";

    private ReminderScheduler() {}

    public static LazarilloStore.ReminderItem findContextualDueReminder(Context c) {
        String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
        Calendar now = Calendar.getInstance();
        int nowMins = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE);

        for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(c)) {
            if (r.isAlarm()) continue; // wake-up alarms only ring at their time
            if (today.equals(r.confirmedDate)) continue;
            if (r.isOneDayOnly() && !today.equals(r.dateIso)) continue; // fasting alert for another day
            int targetMins = parseHmToMinutes(r.timeHm);
            if (targetMins < 0) continue;
            int diff = nowMins - targetMins; // positive = past target time
            if (diff >= -30 && diff <= 90) {
                return r;
            }
        }
        return null;
    }

    /**
     * Arms one alarm per reminder in the list and cancels every alarm armed earlier for a
     * reminder that is no longer there (deleted in LazarilloOS Familia, or switched off).
     */
    public static void rescheduleAll(Context c) {
        List<LazarilloStore.ReminderItem> list = LazarilloStore.reminders(c);
        String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
        Set<String> keep = new HashSet<>();
        for (LazarilloStore.ReminderItem r : list) {
            keep.add(r.id);
            scheduleNext(c, r, today.equals(r.confirmedDate));
        }
        for (String id : LazarilloStore.armedAlarmIds(c)) {
            if (!keep.contains(id)) cancel(c, id);
        }
    }

    /**
     * Arms the next alarm for this reminder. Daily reminders ring every day (tomorrow when
     * skipToday or today's time has passed); fasting alerts ring only on their day, never again.
     * A snooze still in the future wins over the regular time.
     */
    public static void scheduleNext(Context c, LazarilloStore.ReminderItem r, boolean skipToday) {
        if (skipToday) LazarilloStore.setSnoozedUntil(c, r.id, 0L);
        long snooze = LazarilloStore.snoozedUntil(c, r.id);
        if (snooze > System.currentTimeMillis()) {
            scheduleAtMillis(c, r.id, snooze);
            return;
        }
        int mins = parseHmToMinutes(r.timeHm);
        if (mins < 0) {
            cancel(c, r.id);
            return;
        }
        Calendar cal = Calendar.getInstance();
        if (r.isOneDayOnly()) {
            Date day = parseDay(r.dateIso);
            if (day == null) {
                cancel(c, r.id);
                return;
            }
            cal.setTime(day);
        }
        cal.set(Calendar.HOUR_OF_DAY, mins / 60);
        cal.set(Calendar.MINUTE, mins % 60);
        cal.set(Calendar.SECOND, 0);
        cal.set(Calendar.MILLISECOND, 0);
        // Add +20 min grace window so contextual post-call/screen-on hook gets first chance gently!
        // Wake-up alarms have no such hook: they ring at their exact time.
        if (!r.isAlarm()) cal.add(Calendar.MINUTE, 20);
        if (r.isOneDayOnly()) {
            if (r.dateIso.equals(r.confirmedDate) || cal.getTimeInMillis() <= System.currentTimeMillis()) {
                cancel(c, r.id); // its day is over or already acknowledged
                return;
            }
        } else if (skipToday || cal.getTimeInMillis() <= System.currentTimeMillis()) {
            cal.add(Calendar.DAY_OF_YEAR, 1);
        }
        scheduleAtMillis(c, r.id, cal.getTimeInMillis());
    }

    /**
     * When the next wake-up alarm rings (epoch ms), or 0 when there is none. An alarm already
     * switched off today, or whose time has passed, rings tomorrow.
     */
    public static long nextAlarmAtMillis(Context c) {
        String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
        long now = System.currentTimeMillis();
        long best = 0L;
        for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(c)) {
            if (!r.isAlarm()) continue;
            int mins = parseHmToMinutes(r.timeHm);
            if (mins < 0) continue;
            Calendar cal = Calendar.getInstance();
            cal.set(Calendar.HOUR_OF_DAY, mins / 60);
            cal.set(Calendar.MINUTE, mins % 60);
            cal.set(Calendar.SECOND, 0);
            cal.set(Calendar.MILLISECOND, 0);
            if (today.equals(r.confirmedDate) || cal.getTimeInMillis() <= now) cal.add(Calendar.DAY_OF_YEAR, 1);
            if (best == 0L || cal.getTimeInMillis() < best) best = cal.getTimeInMillis();
        }
        return best;
    }

    /**
     * Qué toca con una medicina sin confirmar (MedEscalation): reaviso en el
     * móvil o aviso a la familia, con la ventana de la toma (30/60/120).
     * Las alarmas de despertar y los avisos de ayunas no escalan: no son
     * tomas (MedConfirmPolicy en Familia dice lo mismo). Lo ejecuta
     * MedEscalationRunner tras el flag de familia.
     */
    public static MedEscalation.Action escalationFor(Context c, LazarilloStore.ReminderItem r,
                                                     boolean alreadyEscalated) {
        if (r.isAlarm() || r.fastingAlert) return MedEscalation.Action.NONE;
        String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
        if (r.isOneDayOnly() && !today.equals(r.dateIso)) return MedEscalation.Action.NONE;
        int targetMins = parseHmToMinutes(r.timeHm);
        if (targetMins < 0) return MedEscalation.Action.NONE;
        Calendar now = Calendar.getInstance();
        int nowMins = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE);
        boolean snoozed = LazarilloStore.snoozedUntil(c, r.id) > System.currentTimeMillis();
        return MedEscalation.decide(nowMins - targetMins, today.equals(r.confirmedDate),
                snoozed, alreadyEscalated, r.medWindowMin);
    }

    public static void snoozeMinutes(Context c, String reminderId, int minutes) {
        long at = System.currentTimeMillis() + minutes * 60_000L;
        LazarilloStore.setSnoozedUntil(c, reminderId, at);
        scheduleAtMillis(c, reminderId, at);
    }

    /** Called when an alarm has just rung: arm the following one so a missed day never stops it. */
    public static void onAlarmFired(Context c, LazarilloStore.ReminderItem r) {
        LazarilloStore.setSnoozedUntil(c, r.id, 0L);
        scheduleNext(c, r, true);
    }

    public static void cancel(Context c, String reminderId) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am != null) am.cancel(alarmIntent(c, reminderId));
        LazarilloStore.setSnoozedUntil(c, reminderId, 0L);
        LazarilloStore.setAlarmArmed(c, reminderId, false);
    }

    private static PendingIntent alarmIntent(Context c, String reminderId) {
        Intent intent = new Intent(c, MedicationAlarmReceiver.class)
                .setAction(MedicationAlarmReceiver.ACTION_MEDICATION_ALARM)
                .putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, reminderId);
        return PendingIntent.getBroadcast(c, Math.abs(reminderId.hashCode()), intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static void scheduleAtMillis(Context c, String reminderId, long triggerAtMs) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am == null) return;
        PendingIntent pi = alarmIntent(c, reminderId);
        PendingIntent showUi = PendingIntent.getActivity(
                c, Math.abs(reminderId.hashCode()), new Intent(c, HomeActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try {
            am.setAlarmClock(new AlarmManager.AlarmClockInfo(triggerAtMs, showUi), pi);
            LazarilloStore.setAlarmArmed(c, reminderId, true);
        } catch (RuntimeException e) {
            Log.w(TAG, "setAlarmClock fallback", e);
        }
    }

    private static Date parseDay(String iso) {
        try {
            SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
            f.setLenient(false);
            return f.parse(iso);
        } catch (ParseException e) {
            return null;
        }
    }

    static int parseHmToMinutes(String hm) {
        if (hm == null || !hm.contains(":")) return -1;
        try {
            String[] p = hm.trim().split(":");
            return Integer.parseInt(p[0]) * 60 + Integer.parseInt(p[1]);
        } catch (NumberFormatException e) {
            return -1;
        }
    }
}
