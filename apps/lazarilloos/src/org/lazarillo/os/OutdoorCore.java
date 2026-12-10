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
 * Evidencia exigida (auditoría 10 dic 2026, dos rondas):
 *
 * - El GPS que alimenta la geocerca de exterior tiene que ser FRESCO
 *   (≤ 30 min, la caducidad con que el móvil publica al mapa de familia),
 *   con precisión apta (≤ 100 m) y NUEVO: un mismo fix releído cada tick no
 *   cuenta como observación nueva, y los fixes inaptos no tocan el fence de
 *   exterior (el servicio usa un FenceCore separado del de alertas).
 * - "Fuera sostenido" exige al menos DOS observaciones aptas distintas y
 *   FUERA_MIN_MS (5 min) desde la primera; un hueco sin observación apta
 *   mayor que OBS_GAP_MAX_MS rompe la sostenibilidad y reinicia la cuenta.
 * - La pérdida de pulsera tiene que estar CONFIRMADA DE FORMA CONTINUA y en
 *   el propio tick de activación: TAG_DESCONOCIDA (sin pulsera, fetch
 *   fallido o dato caducado) invalida el reloj, no lo pausa. Un hueco
 *   desconocido jamás suma tiempo de pérdida.
 * - "Sin zona home configurada" apaga la función de verdad: si el exterior
 *   estaba activo y la familia borra la última zona home, se desactiva.
 *   "Sin muestra apta" sí conserva el modo (histéresis).
 * - Política de reinicio: si antes del reinicio el estado persistido era
 *   "dentro" y la primera observación apta nueva es "fuera", eso cuenta
 *   como salida observada; la activación sigue exigiendo las dos
 *   observaciones y los dos temporizadores. Un arranque con punto fuera
 *   nunca declara al instante.
 *
 * Tercera ronda (auditoría 10 dic 2026):
 *
 * - El modo y el fix se publican EMPAREJADOS: el servicio decide el modo
 *   en el tick (modoPosicionSync) y el sync lo envía con el fix que lo
 *   justifica, sin releer estado en otro hilo. exterior_gps exige que el
 *   fix del MISMO tick pase la misma puerta de aptitud que la geocerca
 *   (fixAptoParaExterior); un fix reciente pero impreciso se publica como
 *   sin_posicion y SIN coordenadas.
 * - Los fixes se comparan por reloj MONOTÓNICO estrictamente creciente
 *   (elapsedRealtime, como bestLastLocation): un fix igual o más viejo que
 *   el último evaluado se ignora. Los DOS temporizadores (fuera sostenido
 *   y pérdida confirmada) y los huecos se miden en monotónico: un ajuste
 *   del reloj de pared no puede simular cinco minutos de evidencia.
 * - Las marcas y temporizadores monotónicos solo son comparables dentro
 *   del mismo arranque, identificado con Settings.Global.BOOT_COUNT (como
 *   AlertCenter), no con el reloj de pared. Un reinicio del dispositivo es
 *   un hueco no medible: la evidencia de tramo (fueraDesde/obsFuera), las
 *   marcas de fix y el reloj de pérdida NO lo sobreviven (el modo exterior
 *   activo sí, por histéresis). Y defensivamente: un "fuera" sin tramo
 *   abierto (fueraDesde < 0) empieza el tramo con ESA observación, nunca
 *   hereda un cronómetro.
 * - Las fechas FUTURAS no son frescura: un updated_at de pulsera por
 *   encima del reloj local (más allá del desfase FUTURO_SKEW_MS) se trata
 *   como DESCONOCIDA, igual que un dato caducado.
 *
 * Núcleo puro, testable en host: nada de Android aquí. El servicio le da el
 * estado persistido con LazarilloStore y llama a evaluar() en cada tick.
 */
public final class OutdoorCore {

    /** Pérdida de pulsera confirmada y continua antes de creer la salida. */
    public static final long TAG_LOST_MS = 5 * 60_000L;
    /** Tiempo fuera (con observaciones aptas) antes de declarar el exterior. */
    public static final long FUERA_MIN_MS = 5 * 60_000L;
    /** Hueco sin observación apta que rompe el "fuera sostenido". */
    public static final long OBS_GAP_MAX_MS = 30 * 60_000L;

    /** Geocerca de exterior sin observación apta nueva este tick. */
    public static final int FENCE_SIN_MUESTRA = -1;
    /** Geocerca de exterior: fuera de toda zona home (observación apta nueva). */
    public static final int FENCE_FUERA = 0;
    /** Geocerca de exterior: dentro de alguna zona home (observación apta nueva). */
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
    /** Frescura del zone_state de la nube para contar como evidencia. */
    public static final long BAND_CLOUD_MAX_AGE_MS = 10 * 60_000L;
    /** Desfase de reloj tolerado entre móvil y nube; más allá, una fecha
     *  FUTURA se trata como dato no válido (nunca como fresco). */
    public static final long FUTURO_SKEW_MS = 2 * 60_000L;
    /** Modo de posición publicado (migración 021): UWB de casa. */
    public static final String MODO_CASA_UWB = "casa_uwb";
    /** Modo de posición publicado: GPS del móvil con fix apto. */
    public static final String MODO_EXTERIOR_GPS = "exterior_gps";
    /** Modo de posición publicado: exterior declarado sin fix apto. */
    public static final String MODO_SIN_POSICION = "sin_posicion";

    /**
     * True si un fix vale para la geocerca de exterior: fresco (≤ 30 min,
     * la misma caducidad con que el móvil publica posición a la familia) y
     * con precisión razonable. Un GPS de horas o un punto de red de
     * kilómetros jamás alimenta la geocerca de exterior.
     */
    public static boolean fixAptoParaExterior(long ageMs, boolean hasAccuracy, float accuracyM) {
        return ageMs <= FIX_MAX_AGE_MS && hasAccuracy && accuracyM <= FIX_MAX_ACCURACY_M;
    }

    /**
     * Estado de la pulsera según la nube, en tres valores que NO se
     * colapsan: pérdida CONFIRMADA (no_fix/offline fresco), señal viva (ok
     * fresco) o DESCONOCIDA (sin pulsera, fetch fallido —la caché se vacía—
     * o dato caducado). Solo la pérdida confirmada alimenta el reloj.
     */
    public static int estadoTagDesdeNube(String zoneState, long updatedAtMs, long nowMs) {
        if (zoneState == null || zoneState.isEmpty()) return TAG_DESCONOCIDA;
        // Fecha FUTURA más allá del desfase tolerado: dato inválido, no fresco.
        if (updatedAtMs - nowMs > FUTURO_SKEW_MS) return TAG_DESCONOCIDA;
        if (updatedAtMs <= 0 || nowMs - updatedAtMs > BAND_CLOUD_MAX_AGE_MS) return TAG_DESCONOCIDA;
        if ("ok".equals(zoneState)) return TAG_OK;
        if ("no_fix".equals(zoneState) || "offline".equals(zoneState)) return TAG_PERDIDA;
        return TAG_DESCONOCIDA;
    }

    /**
     * Modo de posición que el sync publica (migración 021), decidido en el
     * tick del servicio y EMPAREJADO con el fix que lo justifica: un
     * exterior activo solo se publica como exterior_gps cuando el fix del
     * MISMO tick pasa la puerta de aptitud (fixAptoParaExterior). Con fix
     * ausente, viejo o impreciso se declara sin_posicion y no se publican
     * coordenadas: la familia no rotula "Fuera de casa" ni esconde la
     * pulsera con un punto que la propia geocerca de exterior rechazó.
     */
    public static String modoPosicionSync(boolean exterior, boolean fixApto) {
        if (!exterior) return MODO_CASA_UWB;
        return fixApto ? MODO_EXTERIOR_GPS : MODO_SIN_POSICION;
    }

    /**
     * True si el móvil NO se reinició entre dos escrituras de estado,
     * comparando Settings.Global.BOOT_COUNT (como hace AlertCenter): el
     * reloj monotónico (elapsedRealtime) vuelve a cero con cada arranque,
     * así que las marcas y temporizadores mono persistidos solo son
     * comparables dentro del mismo arranque. Se prefiere BOOT_COUNT a
     * currentTimeMillis - elapsedRealtime porque este último también salta
     * cuando el usuario o la red ajustan el reloj de pared.
     */
    public static boolean mismaBoot(long bootCountPersistido, long bootCountActual) {
        return bootCountPersistido >= 0 && bootCountPersistido == bootCountActual;
    }

    /** Estado de la geocerca de casa: -1 desconocido, 0 fuera, 1 dentro. */
    private int dentroCasa = -1;
    /** Marca MONOTÓNICA (elapsedRealtime ms) de la primera observación apta
     *  fuera del tramo actual; -1 = no hay tramo abierto. */
    private long fueraDesdeMonoMs = -1;
    /** Observaciones aptas DISTINTAS fuera en el tramo actual. */
    private int obsFuera = 0;
    /** Marca MONOTÓNICA (ms de elapsedRealtime) del último fix evaluado:
     *  deduplicación y orden estrictamente creciente; solo comparable
     *  dentro del mismo arranque del dispositivo. */
    private long ultimoFixMonoMs = -1;
    /** Marca monotónica de la última observación apta (detecta huecos sin
     *  depender del reloj de pared). Misma comparabilidad que arriba. */
    private long ultimaObsMonoMs = -1;
    /** Marca MONOTÓNICA en que la pulsera pasó a pérdida confirmada; -1 =
     *  no perdida. Medirla en monotónico impide que un ajuste del reloj de
     *  pared simule minutos de pérdida continua. */
    private long tagPerdidaDesdeMonoMs = -1;
    private boolean exterior;
    /** Wall ms de la entrada en modo exterior (solo informativo; no decide). */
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

    public long fueraDesdeMonoMs() {
        return fueraDesdeMonoMs;
    }

    public int obsFuera() {
        return obsFuera;
    }

    public long tagPerdidaDesdeMonoMs() {
        return tagPerdidaDesdeMonoMs;
    }

    public long ultimoFixMonoMs() {
        return ultimoFixMonoMs;
    }

    public long ultimaObsMonoMs() {
        return ultimaObsMonoMs;
    }

    /**
     * Restaura el estado persistido (arranque del servicio). Las marcas y
     * temporizadores monotónicos llegan ya validados por el llamador con
     * mismaBoot (BOOT_COUNT): si el dispositivo se reinició desde la
     * persistencia, deben llegar TODOS a -1 (tramo, marcas de fix y reloj
     * de pérdida), porque un reinicio es un hueco no medible y ningún
     * cronómetro de evidencia lo sobrevive. exteriorDesdeMs es wall y solo
     * informativo: sí puede conservarse.
     */
    public void restaurar(int dentroCasa, long fueraDesdeMonoMs, int obsFuera,
                          long ultimoFixMonoMs, long ultimaObsMonoMs, long tagPerdidaDesdeMonoMs,
                          boolean exterior, long exteriorDesdeMs) {
        this.dentroCasa = dentroCasa;
        this.fueraDesdeMonoMs = fueraDesdeMonoMs;
        this.obsFuera = obsFuera;
        this.ultimoFixMonoMs = ultimoFixMonoMs;
        this.ultimaObsMonoMs = ultimaObsMonoMs;
        this.tagPerdidaDesdeMonoMs = tagPerdidaDesdeMonoMs;
        this.exterior = exterior;
        this.exteriorDesdeMs = exterior ? exteriorDesdeMs : -1;
    }

    private void limpiarEvidenciaFuera() {
        fueraDesdeMonoMs = -1;
        obsFuera = 0;
    }

    /**
     * Evalúa el modo con los datos del tick.
     *
     * @param fence     FENCE_DENTRO / FENCE_FUERA solo cuando el servicio
     *                  tiene un fix apto (fixAptoParaExterior) alimentado a
     *                  un FenceCore dedicado; FENCE_SIN_MUESTRA si el fix es
     *                  viejo, impreciso o inexistente (no se evalúa, el modo
     *                  se conserva); FENCE_SIN_ZONA si no hay zona home
     *                  configurada (apaga el modo, aunque estuviera activo).
     * @param tag       TAG_OK / TAG_PERDIDA / TAG_DESCONOCIDA según
     *                  estadoTagDesdeNube. TAG_DESCONOCIDA invalida el reloj
     *                  de pérdida: no suma huecos.
     * @param fixMonoMs  marca MONOTÓNICA (elapsedRealtime ms) del fix
     *                   evaluado. Deduplicación y orden estrictamente
     *                   creciente: un fix con marca igual o MENOR que el
     *                   último evaluado se ignora (releído o desordenado).
     *                   Se ignora con FENCE_SIN_MUESTRA/FENCE_SIN_ZONA.
     * @param nowMonoMs  reloj MONOTÓNICO del tick: los dos temporizadores
     *                   (fuera sostenido, pérdida confirmada) se miden con
     *                   él, para que un ajuste del reloj de pared no simule
     *                   minutos de evidencia.
     * @param nowWallMs  reloj de pared del tick: solo para la marca
     *                   informativa exteriorDesdeMs.
     * @return true si el modo cambió en esta evaluación.
     */
    public boolean evaluar(int fence, int tag, long fixMonoMs, long nowMonoMs, long nowWallMs) {
        boolean antes = exterior;

        // Pulsera: la pérdida tiene que estar confirmada de forma continua.
        if (tag == TAG_PERDIDA) {
            if (tagPerdidaDesdeMonoMs < 0) tagPerdidaDesdeMonoMs = nowMonoMs;
        } else {
            tagPerdidaDesdeMonoMs = -1;
            if (tag == TAG_OK) {
                // La UWB ve al mayor en casa: manda sobre cualquier GPS.
                exterior = false;
                exteriorDesdeMs = -1;
            }
        }

        switch (fence) {
            case FENCE_SIN_ZONA:
                // La familia retiró la última zona home: función apagada.
                dentroCasa = -1;
                limpiarEvidenciaFuera();
                exterior = false;
                exteriorDesdeMs = -1;
                break;
            case FENCE_DENTRO:
            case FENCE_FUERA:
                // Reloj monotónico estrictamente creciente: un fix releído
                // (igual) o desordenado (menor) NO es muestra nueva.
                if (fixMonoMs <= ultimoFixMonoMs) break;
                ultimoFixMonoMs = fixMonoMs;
                if (fence == FENCE_DENTRO) {
                    dentroCasa = 1;
                    limpiarEvidenciaFuera();
                    exterior = false;
                    exteriorDesdeMs = -1;
                } else {
                    if (dentroCasa != 0) {
                        dentroCasa = 0;
                        fueraDesdeMonoMs = nowMonoMs;
                        obsFuera = 0;
                    } else if (fueraDesdeMonoMs < 0
                            || (ultimaObsMonoMs >= 0
                                    && fixMonoMs - ultimaObsMonoMs > OBS_GAP_MAX_MS)) {
                        // Sin tramo abierto (p. ej. restauración tras un
                        // reinicio del dispositivo) el tramo empieza con
                        // ESTA observación: nunca se hereda un cronómetro.
                        // Un hueco largo sin observación apta también rompe
                        // el "sostenido".
                        fueraDesdeMonoMs = nowMonoMs;
                        obsFuera = 0;
                    }
                    obsFuera++;
                    ultimaObsMonoMs = fixMonoMs;
                    // Activación: dos observaciones aptas distintas, fuera
                    // sostenido ≥ FUERA_MIN_MS y pérdida CONFIRMADA en este
                    // mismo tick (tagPerdidaDesdeMonoMs >= 0 implica
                    // TAG_PERDIDA ahora: cualquier otro estado lo invalida
                    // arriba). Ambos cronómetros son monotónicos.
                    if (!exterior && obsFuera >= 2
                            && tagPerdidaDesdeMonoMs >= 0
                            && nowMonoMs - fueraDesdeMonoMs >= FUERA_MIN_MS
                            && nowMonoMs - tagPerdidaDesdeMonoMs >= TAG_LOST_MS) {
                        exterior = true;
                        exteriorDesdeMs = nowWallMs;
                    }
                }
                break;
            default:
                // FENCE_SIN_MUESTRA: GPS viejo/ausente/impreciso: se conserva.
                break;
        }
        return exterior != antes;
    }
}
