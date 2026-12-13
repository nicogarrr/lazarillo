package org.lazarillo.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;

/**
 * Aviso de agenda que llega solo (docs/AGENDA.md §7): tarjeta en Inicio
 * y, si puede, una frase en voz alta. Receptor propio NO exportado: solo
 * lo despierta el PendingIntent explícito de AgendaScheduler.
 *
 * Con el flag apagado no hace nada. Ocupada (llamada, micrófono, otra
 * tarjeta) espera 2 min sin contar intento; en silencio, pantalla sin
 * sonido y reintento de voz a los 10 min; de noche no habla salvo cita
 * nocturna. Sin respuesta no dispara alarma ni escalado: queda el
 * estado visible para la familia.
 */
public final class AgendaAlarmReceiver extends BroadcastReceiver {

    static final String ACTION_AGENDA_ALARM = "org.lazarillo.os.ACTION_AGENDA_ALARM";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !ACTION_AGENDA_ALARM.equals(intent.getAction())) return;
        if (!AgendaStore.enabled(context)) {
            AgendaScheduler.cancel(context);
            return;
        }
        LocalDateTime now = LocalDateTime.now();
        List<AgendaRules.NoticeWindow> due = new ArrayList<>();
        for (AgendaRules.NoticeWindow w
                : AgendaRules.dueWindows(AgendaStore.events(context), now)) {
            if (!AgendaStore.ackState(context, w.ackKey()).confirmed()) due.add(w);
        }
        if (due.isEmpty()) {
            AgendaScheduler.reschedule(context);
            return;
        }
        // El aviso se ha dado: la tarjeta queda en Inicio (§8) y el ack
        // day_before_at/same_day_at se encola para la familia.
        for (AgendaRules.NoticeWindow w : due) AgendaStore.recordNoticeGiven(context, w);
        context.sendBroadcast(new Intent(FamilySyncClient.ACTION_SYNCED)
                .setPackage(context.getPackageName()));

        boolean busy = LazarilloInCallService.currentCall() != null
                || MicBusy.now() || NoticeActivity.isShowing()
                || AgendaActivity.isShowing();
        if (busy) {
            AgendaScheduler.deferMinutes(context, 2);
            return;
        }
        AudioManager am = context.getSystemService(AudioManager.class);
        boolean ringerNormal = am == null
                || am.getRingerMode() == AudioManager.RINGER_MODE_NORMAL;
        boolean quiet = LazarilloStore.isTemporaryQuietActive(context);

        List<AgendaRules.NoticeWindow> toSpeak = new ArrayList<>();
        for (AgendaRules.NoticeWindow w : due) {
            AgendaStore.AckState s = AgendaStore.ackState(context, w.ackKey());
            boolean first = s.attempts == 0;
            LocalDateTime firstSpoken = s.firstSpokenMs > 0
                    ? LocalDateTime.ofInstant(java.time.Instant.ofEpochMilli(s.firstSpokenMs),
                            java.time.ZoneId.systemDefault())
                    : null;
            boolean retry = AgendaRules.retryDue(firstSpoken, s.attempts, now, w,
                    s.confirmed(), s.seen());
            if ((first || retry)
                    && AgendaRules.voiceAllowed(w, now, false, quiet, ringerNormal)) {
                toSpeak.add(w);
            }
        }
        if (!toSpeak.isEmpty()) {
            String phrase = AgendaRules.speechPhrase(toSpeak, now.toLocalDate());
            Context app = context.getApplicationContext();
            List<AgendaRules.NoticeWindow> spoken = new ArrayList<>(toSpeak);
            VoiceSpeaker.speakWithCallback(app, phrase, () -> {
                // spoken_at solo cuando la frase terminó (§3).
                AgendaStore.recordSpoken(app, spoken);
                AgendaScheduler.reschedule(app);
            });
        } else if (quiet || !ringerNormal) {
            // Pantalla sin sonido: reintento de voz en 10 min (§7), si la
            // tarjeta sigue viva entonces.
            AgendaScheduler.deferMinutes(context, 10);
            return;
        }
        AgendaScheduler.reschedule(context);
    }
}
