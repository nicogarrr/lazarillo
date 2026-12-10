package org.lazarillo.os;

/**
 * Modo exterior (A2, 10 dic 2026): decide cuándo la posición oficial del
 * mayor deja de ser la UWB de casa y pasa a ser el GPS de este móvil.
 *
 * Regla acordada con Nico (10 dic 2026): SALIDA de la geocerca de casa
 * (zona kind='home') + pulsera sin posición (zone_state no_fix/offline)
 * mantenido al menos TAG_LOST_MS (5 min) → exterior. La vuelta la declara la
 * ENTRADA en la geocerca o la pulsera volviendo a 'ok' (la verdad indoor de
 * la UWB manda sobre el GPS, que puede quedarse clavado fuera al volver).
 *
 * Jamás declara una salida con el GPS apagado o sin fix: sin muestra usable
 * la geocerca no se evalúa y el modo se conserva (histéresis, como el modo
 * silencio de iglesia). Sin zona 'home' configurada no hay geocerca de
 * salida y el modo exterior nunca se activa.
 *
 * Núcleo puro, testable en host: nada de Android aquí. El servicio le da el
 * estado persistido con LazarilloStore y llama a evaluar() en cada tick.
 */
public final class OutdoorCore {

    /** Pulsera sin posición mantenida antes de creer la salida. */
    public static final long TAG_LOST_MS = 5 * 60_000L;

    /** Estado de la geocerca de casa: -1 desconocido, 0 fuera, 1 dentro. */
    private int dentroCasa = -1;
    /** Wall ms en que la pulsera pasó a no-ok; -1 = ahora mismo con señal. */
    private long tagNotOkDesdeMs = -1;
    private boolean exterior;
    private long exteriorDesdeMs = -1;

    public boolean esExterior() {
        return exterior;
    }

    /** Wall ms de la entrada en modo exterior; -1 si está en modo casa. */
    public long exteriorDesdeMs() {
        return exteriorDesdeMs;
    }

    /** -1 desconocido, 0 fuera, 1 dentro. */
    public int dentroCasa() {
        return dentroCasa;
    }

    public long tagNotOkDesdeMs() {
        return tagNotOkDesdeMs;
    }

    /** Restaura el estado persistido (arranque del servicio). */
    public void restaurar(int dentroCasa, long tagNotOkDesdeMs, boolean exterior, long exteriorDesdeMs) {
        this.dentroCasa = dentroCasa;
        this.tagNotOkDesdeMs = tagNotOkDesdeMs;
        this.exterior = exterior;
        this.exteriorDesdeMs = exterior ? exteriorDesdeMs : -1;
    }

    /**
     * Evalúa el modo con los datos del tick.
     *
     * @param dentroCasaAhora null = sin muestra GPS usable (no se evalúa la
     *                        geocerca); true/false = dentro/fuera de alguna
     *                        zona 'home' conocida; null también si no hay
     *                        zona 'home' configurada (función desactivada).
     * @param tagOk           true = la pulsera reporta zone_state 'ok'
     *                        reciente; false = no_fix/offline o sin datos de
     *                        pulsera (sin pulsera no hay verdad indoor, así
     *                        que la salida la decide solo la geocerca).
     * @param nowMs           wall clock ms del tick.
     * @return true si el modo cambió en esta evaluación.
     */
    public boolean evaluar(Boolean dentroCasaAhora, boolean tagOk, long nowMs) {
        boolean antes = exterior;

        if (tagOk) {
            tagNotOkDesdeMs = -1;
            // La UWB ve al mayor en casa: manda sobre cualquier GPS.
            exterior = false;
            exteriorDesdeMs = -1;
        } else if (tagNotOkDesdeMs < 0) {
            tagNotOkDesdeMs = nowMs;
        }

        if (dentroCasaAhora != null) {
            if (dentroCasaAhora) {
                dentroCasa = 1;
                exterior = false;
                exteriorDesdeMs = -1;
            } else {
                dentroCasa = 0;
                if (!exterior && tagNotOkDesdeMs >= 0
                        && nowMs - tagNotOkDesdeMs >= TAG_LOST_MS) {
                    exterior = true;
                    exteriorDesdeMs = nowMs;
                }
            }
        }
        return exterior != antes;
    }
}
