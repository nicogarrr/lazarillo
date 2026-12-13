package org.lazarillo.os;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;

/**
 * Una sola alarma exacta para el próximo aviso o la próxima voz de la
 * agenda (docs/AGENDA.md §6.1), como las medicinas (setAlarmClock).
 * Con el flag apagado no arma nada y cancela lo que hubiera: la agenda
 * no existe en ese móvil hasta que la familia la enciende con PIN.
 */
final class AgendaScheduler {

    private AgendaScheduler() {}

    private static final String TAG = "LazarilloAgenda";
    private static final int REQUEST_CODE = 0xA6E1DA;

    /** Reprograma desde el reloj local, antes de cualquier red (§6.1). */
    static void reschedule(Context c) {
        if (!AgendaStore.enabled(c)) {
            cancel(c);
            return;
        }
        LocalDateTime now = LocalDateTime.now();
        LocalDateTime next = nextTrigger(c, now);
        if (next == null) {
            cancel(c);
            return;
        }
        long atMs = next.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli();
        // Un aviso ya en curso al arrancar/actualizar se mira enseguida.
        atMs = Math.max(atMs, System.currentTimeMillis() + 2_000L);
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am == null) return;
        PendingIntent showUi = PendingIntent.getActivity(
                c, REQUEST_CODE, new Intent(c, HomeActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try {
            am.setAlarmClock(new AlarmManager.AlarmClockInfo(atMs, showUi), alarmIntent(c));
        } catch (RuntimeException e) {
            Log.w(TAG, "setAlarmClock agenda", e);
        }
    }

    /** Aplaza la mirada (ocupada/silencio): esa espera no cuenta intento (§7). */
    static void deferMinutes(Context c, int minutes) {
        if (!AgendaStore.enabled(c)) {
            cancel(c);
            return;
        }
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am == null) return;
        long atMs = System.currentTimeMillis() + Math.max(1, minutes) * 60_000L;
        PendingIntent showUi = PendingIntent.getActivity(
                c, REQUEST_CODE, new Intent(c, HomeActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try {
            am.setAlarmClock(new AlarmManager.AlarmClockInfo(atMs, showUi), alarmIntent(c));
        } catch (RuntimeException e) {
            Log.w(TAG, "setAlarmClock agenda defer", e);
        }
    }

    static void cancel(Context c) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am != null) am.cancel(alarmIntent(c));
    }

    private static PendingIntent alarmIntent(Context c) {
        Intent intent = new Intent(c, AgendaAlarmReceiver.class)
                .setAction(AgendaAlarmReceiver.ACTION_AGENDA_ALARM);
        return PendingIntent.getBroadcast(c, REQUEST_CODE, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /**
     * Próximo instante que hay que mirar: un aviso en curso sin confirmar
     * (ahora), un reintento de voz (+10/+30) o el próximo aviso futuro.
     */
    static LocalDateTime nextTrigger(Context c, LocalDateTime now) {
        List<AgendaRules.Event> events = AgendaStore.events(c);
        LocalDateTime best = AgendaRules.nextFireAfter(events, now);
        for (AgendaRules.NoticeWindow w : AgendaRules.dueWindows(events, now)) {
            AgendaStore.AckState s = AgendaStore.ackState(c, w.ackKey());
            if (s.confirmed()) continue;
            if (s.attempts == 0) return now;
            if (s.firstSpokenMs > 0 && s.attempts < AgendaRules.MAX_SPOKEN_ATTEMPTS
                    && !s.seen()) {
                LocalDateTime first = LocalDateTime.ofInstant(
                        java.time.Instant.ofEpochMilli(s.firstSpokenMs),
                        ZoneId.systemDefault());
                LocalDateTime retry = first.plusMinutes(
                        AgendaRules.RETRY_AFTER_MIN[s.attempts - 1]);
                if (retry.isBefore(w.expiresAt)
                        && (best == null || retry.isBefore(best))) {
                    best = retry.isBefore(now) ? now : retry;
                }
            }
        }
        return best;
    }
}
