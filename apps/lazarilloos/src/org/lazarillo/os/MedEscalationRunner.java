package org.lazarillo.os;

import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;
import android.util.Log;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.Locale;

/**
 * Ejecuta MedEscalation extremo a extremo en el móvil del mayor.
 *
 * Antes de este frente la política existía sin llamador: nadie reavisaba a
 * los 30 min ni avisaba a la familia al pasar la ventana. Ahora el tick de
 * 30 s de LazarilloCoreService llama aquí, tras el flag de familia
 * (elders.med_escalation_enabled, migración 027, APAGADO por defecto):
 * con el flag apagado tick() es un no-op y nada cambia.
 *
 * Con el flag encendido, por cada toma (una fila elder_reminders = una
 * hora; cada toma confirma y escala por separado):
 *   - a los 30 min sin confirmar (si la ventana lo deja): reaviso en el
 *     móvil, la misma pantalla de confirmación de siempre;
 *   - al pasar la ventana de la familia (30/60/120 min): aviso a la
 *     familia por la vía de aviso EXISTENTE (AlertEngine AVISO → cola →
 *     elder_alert_messages → sondeo de Familia Android y webhook/ntfy si
 *     el aprovisionamiento lo configuró; el escalado AVISO de siempre
 *     reavisa si nadie acusa, y en BD arranca el claim de la 022/025).
 *     No hay canal nuevo ni aviso duplicado: una sola alerta por toma,
 *     deduplicada por regla "medicina:<id>|<fecha>|<hora>" en el motor y
 *     por etapa persistida aquí (un reinicio no la repite);
 *   - si confirma tarde: la misma alerta se cierra con «ya confirmó»;
 *   - pasadas 6 h sin confirmar: se cierra por antigüedad, nunca como si
 *     se la hubiera tomado, y nunca se escala tarde de madrugada.
 *
 * Nunca escala alarmas de despertar ni avisos de ayunas (no son tomas).
 * El «avísame en 15 min» suprime el reaviso pero no retrasa a la familia.
 */
public final class MedEscalationRunner {
    private static final String TAG = "LazarilloMedEsc";

    static final int STAGE_NONE = 0;
    static final int STAGE_REWARNED = 1;
    static final int STAGE_ESCALATED = 2;
    static final int STAGE_CLOSED = 3;

    private MedEscalationRunner() {}

    /** Clave de ocurrencia de una toma: la misma de MedConfirmPolicy (Familia). */
    static String occurrenceKey(String reminderId, String dateIso, String timeHm) {
        return (reminderId == null ? "" : reminderId) + "|" + dateIso + "|" + timeHm;
    }

    /** Tick del servicio (30 s). Devuelve cuántas acciones ejecutó. */
    public static synchronized int tick(Context c) {
        return tick(c, System.currentTimeMillis());
    }

    static synchronized int tick(Context c, long nowMs) {
        if (!LazarilloStore.medEscalationEnabled(c)) return 0;
        Calendar now = Calendar.getInstance();
        now.setTimeInMillis(nowMs);
        String today = isoDay(now);
        Calendar keepFrom = (Calendar) now.clone();
        keepFrom.add(Calendar.DAY_OF_YEAR, -2);
        LazarilloStore.pruneMedEscalationStages(c, isoDay(keepFrom));

        int actions = 0;
        for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(c)) {
            if (r.isAlarm() || r.fastingAlert) continue;
            int targetMins = ReminderScheduler.parseHmToMinutes(r.timeHm);
            if (targetMins < 0) continue;
            // La toma más reciente ya vencida: la de hoy, o la de ayer si la
            // de hoy aún no toca (una toma de las 23:00 con ventana de 120
            // escala a la 01:00, ya de madrugada del día siguiente).
            Calendar occ = (Calendar) now.clone();
            occ.set(Calendar.HOUR_OF_DAY, targetMins / 60);
            occ.set(Calendar.MINUTE, targetMins % 60);
            occ.set(Calendar.SECOND, 0);
            occ.set(Calendar.MILLISECOND, 0);
            if (occ.getTimeInMillis() > nowMs) occ.add(Calendar.DAY_OF_YEAR, -1);
            String occDate = isoDay(occ);
            if (r.isOneDayOnly() && !occDate.equals(r.dateIso)) continue;
            int minutesSinceDue = (int) ((nowMs - occ.getTimeInMillis()) / 60_000L);
            String key = occurrenceKey(r.id, occDate, r.timeHm);
            int stage = LazarilloStore.medEscalationStage(c, key);
            if (stage >= STAGE_CLOSED) continue;

            // Confirmada esta toma (confirmed_date de la fecha de la toma, o
            // posterior si confirmó pasada la medianoche).
            boolean confirmed = r.confirmedDate != null
                    && !r.confirmedDate.isEmpty()
                    && r.confirmedDate.compareTo(occDate) >= 0
                    && r.confirmedDate.compareTo(today) <= 0;
            if (confirmed) {
                if (stage == STAGE_ESCALATED) {
                    send(c, r, key, "confirmada", nowMs);
                    actions++;
                }
                LazarilloStore.setMedEscalationStage(c, key, STAGE_CLOSED);
                continue;
            }

            if (minutesSinceDue > MedEscalation.ESCALATE_UNTIL_MIN) {
                // Demasiado tarde para escalar; si la familia ya fue avisada,
                // el aviso se cierra por antigüedad (no por mejoría).
                if (stage == STAGE_ESCALATED) {
                    send(c, r, key, "caducada", nowMs);
                    actions++;
                }
                LazarilloStore.setMedEscalationStage(c, key, STAGE_CLOSED);
                continue;
            }

            boolean snoozed = LazarilloStore.snoozedUntil(c, r.id) > nowMs;
            MedEscalation.Action action = MedEscalation.decide(minutesSinceDue, false,
                    snoozed, stage >= STAGE_ESCALATED, r.medWindowMin);
            if (action == MedEscalation.Action.ESCALATE_FAMILY && stage < STAGE_ESCALATED) {
                send(c, r, key, "sin_confirmar", nowMs);
                LazarilloStore.setMedEscalationStage(c, key, STAGE_ESCALATED);
                actions++;
            } else if (action == MedEscalation.Action.REWARN_ELDER && stage < STAGE_REWARNED) {
                rewarn(c, r);
                LazarilloStore.setMedEscalationStage(c, key, STAGE_REWARNED);
                actions++;
            }
        }
        return actions;
    }

    /**
     * Confirmación en la pantalla de la toma: si la familia ya recibió el
     * aviso de sin confirmar, se cierra al momento (el tick también lo
     * cierra como respaldo). Sin flag o sin aviso previo, no-op.
     */
    public static synchronized void onConfirmed(Context c, LazarilloStore.ReminderItem r) {
        if (c == null || r == null || r.isAlarm() || r.fastingAlert) return;
        if (!LazarilloStore.medEscalationEnabled(c)) return;
        long nowMs = System.currentTimeMillis();
        Calendar now = Calendar.getInstance();
        now.setTimeInMillis(nowMs);
        // La toma confirmada puede ser la de hoy o la de ayer pasada la
        // medianoche: se cierran las etapas escaladas de ambas claves.
        for (int back = 0; back <= 1; back++) {
            Calendar day = (Calendar) now.clone();
            day.add(Calendar.DAY_OF_YEAR, -back);
            String key = occurrenceKey(r.id, isoDay(day), r.timeHm);
            int stage = LazarilloStore.medEscalationStage(c, key);
            if (stage == STAGE_ESCALATED) {
                send(c, r, key, "confirmada", nowMs);
            }
            if (stage < STAGE_CLOSED && back == 0) {
                LazarilloStore.setMedEscalationStage(c, key, STAGE_CLOSED);
            } else if (stage == STAGE_ESCALATED) {
                LazarilloStore.setMedEscalationStage(c, key, STAGE_CLOSED);
            }
        }
    }

    /** Reaviso en el móvil: la pantalla de confirmación de siempre, en voz alta. */
    private static void rewarn(Context c, LazarilloStore.ReminderItem r) {
        Intent ui = new Intent(c, ReminderActivity.class)
                .putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, r.id)
                .putExtra(ReminderActivity.EXTRA_LOUD_ALARM, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        c.startActivity(ui);
    }

    /**
     * Mete el evento en el motor de avisos existente y sube la cola a la
     * nube ya (sin esperar al próximo sync): elder_alert_messages es lo que
     * sondea Familia; el webhook/ntfy lo despacha AlertCenter si está
     * configurado. El push real sigue tras PUSH_REAL_CHANNEL (apagado).
     */
    private static void send(Context c, LazarilloStore.ReminderItem r, String key,
                             String type, long nowMs) {
        AlertCenter.engine(c); // identidad aplicada antes de leer el tag
        AlertEngine.Event ev = new AlertEngine.Event();
        ev.source = "medicina";
        ev.type = type;
        ev.tag = AlertCenter.sosTag(c);
        ev.regla = "medicina:" + key;
        ev.label = cleanLabel(r.title) + " de las " + r.timeHm
                + ", sin confirmar tras " + r.medWindowMin + " min";
        ev.evidenceT = nowMs / 1000L;
        ev.certainty = "OBSERVADO";
        AlertCenter.procesar(c, ev, nowMs / 1000L,
                SystemClock.elapsedRealtime() / 1000L, AlertCenter.bootCount(c));
        Log.i(TAG, "medicina " + type + " ventana=" + r.medWindowMin);
        final Context app = c.getApplicationContext();
        new Thread(() -> FamilySyncClient.uploadAlertMessages(app), "med-esc-upload").start();
    }

    /**
     * El título lo escribe la familia («la pastilla de la caja azul») y viaja
     * en el texto del aviso: se acota y se quitan las palabras que el motor
     * rechaza por lenguaje clínico, para que un título desafortunado no
     * bloquee el aviso entero en cada tick.
     */
    static String cleanLabel(String title) {
        String t = title == null ? "" : title.trim().replaceAll("\\s+", " ");
        if (t.isEmpty()) t = "Medicina";
        String[] banned = {"diagnostico", "diagnóstico", "diagnosis", "emergencia medica",
                "emergencia médica", "ha sufrido", "monitorizacion medica",
                "monitorización médica", "dispositivo medico", "dispositivo médico",
                "salva vidas", "fiabilidad medica", "fiabilidad médica", "paciente"};
        String low = t.toLowerCase(Locale.ROOT);
        for (String b : banned) {
            int i = low.indexOf(b);
            while (i >= 0) {
                t = t.substring(0, i) + t.substring(i + b.length());
                low = t.toLowerCase(Locale.ROOT);
                i = low.indexOf(b);
            }
        }
        t = t.trim().replaceAll("\\s+", " ");
        if (t.isEmpty()) t = "Medicina";
        return t.length() > 80 ? t.substring(0, 80).trim() : t;
    }

    private static String isoDay(Calendar cal) {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date(cal.getTimeInMillis()));
    }
}
