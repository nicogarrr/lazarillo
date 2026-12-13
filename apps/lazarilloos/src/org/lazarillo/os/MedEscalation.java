/*
 * Mejora LazarilloOs sobre la importación de AbueloOS v0.3.0
 * (htsecurity/movil-abuelos, commit 0f4425b, MIT; ver NOTICE).
 */
package org.lazarillo.os;

/**
 * Escalado de una toma de medicina sin confirmar. La pantalla de confirmación
 * ya existe (ReminderActivity: «SÍ, YA ME LA TOMÉ» / «AVÍSAME EN 15 MINUTOS»);
 * esto decide, sin tipos Android, qué toca cuando no hay confirmación:
 * reavisar en el móvil a los 30 min y, pasada la ventana que eligió la
 * familia (30/60/120 min, las mismas opciones que MedConfirmPolicy en
 * Familia; defecto 60), avisar a la familia una sola vez por toma.
 * Nunca escala una toma ya confirmada, una alarma de despertar ni un aviso
 * de ayunas. Quien ejecuta la decisión es MedEscalationRunner, tras el flag
 * de familia (elders.med_escalation_enabled, migración 027, apagado por
 * defecto): con el flag apagado esta política no se llama nunca.
 */
final class MedEscalation {

    enum Action { NONE, REWARN_ELDER, ESCALATE_FAMILY }

    /** Reaviso en el móvil a los 30 min de la hora de la toma (si la ventana lo deja). */
    static final int REWARN_AFTER_MIN = 30;
    /** Ventanas que la familia puede elegir (min sin confirmar hasta avisar). */
    static final int[] WINDOW_CHOICES_MIN = {30, 60, 120};
    /** Ventana cuando la familia no eligió (o eligió algo inválido). */
    static final int DEFAULT_WINDOW_MIN = 60;
    /** Aviso a la familia a los 60 min sin confirmar (ventana por defecto). */
    static final int ESCALATE_AFTER_MIN = DEFAULT_WINDOW_MIN;
    /** Pasadas 6 h ya no se escala: la toma siguiente manda y no se asusta de madrugada. */
    static final int ESCALATE_UNTIL_MIN = 360;

    private MedEscalation() {}

    /** Una ventana elegida, o la de defecto si no es una de las ofrecidas. */
    static int normalizeWindow(int windowMin) {
        for (int choice : WINDOW_CHOICES_MIN) if (choice == windowMin) return choice;
        return DEFAULT_WINDOW_MIN;
    }

    /** Decisión con la ventana por defecto (60 min). */
    static Action decide(int minutesSinceDue, boolean confirmedToday,
                         boolean snoozed, boolean alreadyEscalated) {
        return decide(minutesSinceDue, confirmedToday, snoozed, alreadyEscalated,
                DEFAULT_WINDOW_MIN);
    }

    /**
     * @param minutesSinceDue minutos desde la hora de la toma (negativo = aún no toca)
     * @param confirmed      la mayor ya confirmó esta toma
     * @param snoozed        hay un «avísame en 15 min» vigente
     * @param alreadyEscalated la familia ya recibió el aviso de esta toma
     * @param windowMin      ventana de la familia (30/60/120; otra cosa = 60)
     */
    static Action decide(int minutesSinceDue, boolean confirmed,
                         boolean snoozed, boolean alreadyEscalated, int windowMin) {
        int window = normalizeWindow(windowMin);
        if (confirmed) return Action.NONE;
        if (minutesSinceDue >= window
                && minutesSinceDue <= ESCALATE_UNTIL_MIN
                && !alreadyEscalated) {
            return Action.ESCALATE_FAMILY;
        }
        // Reaviso en el móvil a los 30 min, solo si la ventana deja hueco
        // antes de avisar a la familia (con ventana de 30 el aviso a la
        // familia es lo primero que toca; no se le grita dos veces a la vez).
        // Con snooze vigente no se reavisa: ella ya pidió que le avisen luego.
        // El snooze nunca retrasa el aviso a la familia: la ventana cuenta
        // desde la hora de la toma, no desde el último «avísame luego».
        if (snoozed || minutesSinceDue < REWARN_AFTER_MIN || window <= REWARN_AFTER_MIN) {
            return alreadyEscalated && !snoozed && minutesSinceDue >= REWARN_AFTER_MIN
                    ? Action.REWARN_ELDER : Action.NONE;
        }
        return Action.REWARN_ELDER;
    }
}
