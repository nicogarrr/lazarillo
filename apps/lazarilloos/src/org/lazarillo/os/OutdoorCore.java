package org.lazarillo.os;

/**
 * Modo exterior (A2, 10 dic 2026): decide cuándo la posición oficial del
 * mayor deja de ser la UWB de casa y pasa a ser el GPS de este móvil.
 *
 * Regla aprobada por Nico (10 dic 2026): SALIDA de la geocerca de casa
 * (zona kind='home') + pulsera sin posición CONFIRMADA (zone_state
 * no_fix/offline fresco en la nube) mantenida al menos TAG_LOST_MS (5 min)
 * → exterior. La vuelta la declara la ENTRADA en la geocerca o la pulsera
 * volviendo a 'ok' (la verdad indoor de la UWB manda sobre el GPS).
 *
 * Matices de estado (auditoría 10 dic 2026):
 *
 * - El GPS que evalúa la geocerca de exterior tiene que ser FRESCO y con
 *   precisión apta (fixAptoParaExterior): la histéresis de 3 h del modo
 *   silencio NO vale aquí, porque el modo exterior cambia lo que ve la
 *   familia y el móvil deja de publicar posición a los 30 min sin fix.
 * - "Pulsera sin posición" y "sin datos de pulsera" son cosas distintas:
 *   solo un no_fix/offline CONFIRMADO (fresco) arranca el reloj; un dato
 *   desconocido, viejo o ausente jamás activa el exterior.
 * - "Fuera observado" exige además FUERA_MIN_MS (5 min) sostenidos: un
 *   arranque con punto fuera nunca declara exterior al instante. Política
 *   de reinicio: si antes del reinicio el estado persistido era "dentro"
 *   y el primer fix fresco es "fuera", eso cuenta como salida observada,
 *   pero la activación sigue exigiendo los dos temporizadores (fuera ≥ 5
 *   min Y pérdida de pulsera confirmada ≥ 5 min).
 * - "Sin zona home configurada" apaga la función de verdad: si el exterior
 *   estaba activo y la familia borra la última zona home, el modo se
 *   desactiva (no se conserva indefinidamente). "Sin muestra GPS" sí
 *   conserva el modo (histéresis).
 *
 * Núcleo puro, testable en host: nada de Android aquí. El servicio le da el
 * estado persistido con LazarilloStore y llama a evaluar() en cada tick.
 */
public final class OutdoorCore {

    /** Pulsera sin posición confirmada y mantenida antes de creer la salida. */
    public static final long TAG_LOST_MS = 5 * 60_000L;
    /** Tiempo fuera observado y sostenido antes de declarar el exterior. */
    public static final long FUERA_MIN_MS = 5 * 60_000L;

    /** Geocerca de exterior sin muestra GPS usable este tick. */
    public static final int FENCE_SIN_MUESTRA = -1;
    /** Geocerca de exterior: fuera de toda zona home. */
    public static final int FENCE_FUERA = 0;
    /** Geocerca de exterior: dentro de alguna zona home. */
    public static final int FENCE_DENTRO = 1;
    /** No hay zona home configurada: la función está apagada. */
    public static final int FENCE_SIN_ZONA = 2;

    /** Pulsera: sin datos, dato viejo o fetch fallido (NO es pérdida confirmada). */
    public static final int TAG_DESCONOCIDA = 0;
    /** Pulsera: zone_state 'ok' fresco (la UWB ve al mayor en casa). */
    public static final int TAG_OK = 1;
    /** Pulsera: zone_state no_fix/offline fresco (pérdida confirmada). */
    public static final int TAG_PERDIDA = 2;

    /** Fix con edad apta para declarar exterior: igual que el mapa de familia. */
    public static final long FIX_MAX_AGE_MS = 30 * 60_000L;
    /** Precisión mínima exigida al fix que evalúa la geocerca de exterior. */
    public static final float FIX_MAX_ACCURACY_M = 100f;

    /**
     * True si un fix vale para la geocerca de exterior: fresco (≤ 30 min,
     * la misma caducidad con que el móvil publica posición a la familia) y
     * con precisión razonable. Un GPS de horas o un punto de red de
     * kilómetros jamás declara una salida.
     */
    public static boolean fixAptoParaExterior(long ageMs, boolean hasAccuracy, float accuracyM) {
        return ageMs <= FIX_MAX_AGE_MS && hasAccuracy && accuracyM <= FIX_MAX_ACCURACY_M;
    }

    /** Estado de la geocerca de casa: -1 desconocido, 0 fuera, 1 dentro. */
    private int dentroCasa = -1;
    /** Wall ms del primer fix fuera sostenido; -1 = no estamos fuera. */
    private long fueraDesdeMs = -1;
    /** Wall ms en que la pulsera pasó a pérdida confirmada; -1 = no perdida. */
    private long tagPerdidaDesdeMs = -1;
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

    public long fueraDesdeMs() {
        return fueraDesdeMs;
    }

    public long tagPerdidaDesdeMs() {
        return tagPerdidaDesdeMs;
    }

    /** Restaura el estado persistido (arranque del servicio). */
    public void restaurar(int dentroCasa, long fueraDesdeMs, long tagPerdidaDesdeMs,
                          boolean exterior, long exteriorDesdeMs) {
        this.dentroCasa = dentroCasa;
        this.fueraDesdeMs = fueraDesdeMs;
        this.tagPerdidaDesdeMs = tagPerdidaDesdeMs;
        this.exterior = exterior;
        this.exteriorDesdeMs = exterior ? exteriorDesdeMs : -1;
    }

    /**
     * Evalúa el modo con los datos del tick.
     *
     * @param fence  FENCE_DENTRO / FENCE_FUERA con un fix apto
     *               (fixAptoParaExterior); FENCE_SIN_MUESTRA si el fix es
     *               viejo o impreciso (no se evalúa, el modo se conserva);
     *               FENCE_SIN_ZONA si no hay zona home configurada (apaga el
     *               modo, aunque estuviera activo).
     * @param tag    TAG_OK / TAG_PERDIDA / TAG_DESCONOCIDA según el
     *               zone_state fresco de la nube. Solo TAG_PERDIDA arranca
     *               el reloj de pérdida.
     * @param nowMs  wall clock ms del tick.
     * @return true si el modo cambió en esta evaluación.
     */
    public boolean evaluar(int fence, int tag, long nowMs) {
        boolean antes = exterior;

        if (tag == TAG_OK) {
            tagPerdidaDesdeMs = -1;
            // La UWB ve al mayor en casa: manda sobre cualquier GPS.
            exterior = false;
            exteriorDesdeMs = -1;
        } else if (tag == TAG_PERDIDA && tagPerdidaDesdeMs < 0) {
            tagPerdidaDesdeMs = nowMs;
        }
        // TAG_DESCONOCIDA: ni arranca ni para el reloj; no es evidencia.

        switch (fence) {
            case FENCE_SIN_ZONA:
                // La familia retiró la última zona home: función apagada.
                dentroCasa = -1;
                fueraDesdeMs = -1;
                exterior = false;
                exteriorDesdeMs = -1;
                break;
            case FENCE_DENTRO:
                dentroCasa = 1;
                fueraDesdeMs = -1;
                exterior = false;
                exteriorDesdeMs = -1;
                break;
            case FENCE_FUERA:
                if (dentroCasa != 0) {
                    dentroCasa = 0;
                    fueraDesdeMs = nowMs;
                }
                if (!exterior && tagPerdidaDesdeMs >= 0 && fueraDesdeMs >= 0
                        && nowMs - tagPerdidaDesdeMs >= TAG_LOST_MS
                        && nowMs - fueraDesdeMs >= FUERA_MIN_MS) {
                    exterior = true;
                    exteriorDesdeMs = nowMs;
                }
                break;
            default:
                // FENCE_SIN_MUESTRA: GPS viejo/ausente/impreciso: se conserva.
                break;
        }
        return exterior != antes;
    }
}
