/*
 * Mejora LazarilloOs sobre la importación de AbueloOS v0.3.0
 * (htsecurity/movil-abuelos, commit 0f4425b, MIT; ver NOTICE).
 */
package org.lazarillo.os;

/**
 * Escalado de una toma de medicina sin confirmar. La pantalla de confirmación
 * ya existe (ReminderActivity: «SÍ, YA ME LA TOMÉ» / «AVÍSAME EN 15 MINUTOS»);
 * esto decide, sin tipos Android, qué toca cuando no hay confirmación:
 * reavisar en el móvil y, pasada la ventana, avisar a la familia una sola vez.
 * Nunca escala una toma ya confirmada ni una alarma de despertar.
 */
final class MedEscalation {

    enum Action { NONE, REWARN_ELDER, ESCALATE_FAMILY }

    /** Reaviso en el móvil a los 30 min de la hora de la toma. */
    static final int REWARN_AFTER_MIN = 30;
    /** Aviso a la familia a los 60 min sin confirmar. */
    static final int ESCALATE_AFTER_MIN = 60;
    /** Pasadas 6 h ya no se escala: la toma siguiente manda y no se asusta de madrugada. */
    static final int ESCALATE_UNTIL_MIN = 360;

    private MedEscalation() {}

    /**
     * @param minutesSinceDue minutos desde la hora de la toma (negativo = aún no toca)
     * @param confirmedToday  la mayor ya confirmó hoy (confirmed_date de hoy)
     * @param snoozed         hay un «avísame en 15 min» vigente
     * @param alreadyEscalated la familia ya recibió el aviso de esta toma
     */
    static Action decide(int minutesSinceDue, boolean confirmedToday,
                         boolean snoozed, boolean alreadyEscalated) {
        if (confirmedToday || minutesSinceDue < REWARN_AFTER_MIN) return Action.NONE;
        if (minutesSinceDue >= ESCALATE_AFTER_MIN
                && minutesSinceDue <= ESCALATE_UNTIL_MIN
                && !alreadyEscalated) {
            return Action.ESCALATE_FAMILY;
        }
        // Con snooze vigente no se reavisa: ella ya pidió que le avisen luego.
        if (snoozed) return Action.NONE;
        return Action.REWARN_ELDER;
    }
}
