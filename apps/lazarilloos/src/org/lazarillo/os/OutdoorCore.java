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
 *   el último evaluado se ignora, y la medida de huecos no depende del
 *   reloj de pared. Las marcas monotónicas solo son comparables dentro del
 *   mismo arranque (mismaBoot); un reinicio del dispositivo es un hueco no
 *   medible y la evidencia de "fuera sostenido" no lo sobrevive (el modo
 *   exterior activo sí, por histéresis).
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
    /** Tolerancia al comparar el instante de arranque persistido con el
     *  actual (ruido de cómputo, no de reloj): bootWallMs es estable en ms. */
    public static final long BOOT_SKEW_MS = 10_000L;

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
     * True si el móvil NO se reinició entre dos escrituras de estado. El
     * reloj monotónico (elapsedRealtime) vuelve a cero con cada arranque,
     * así que las marcas mono persistidas solo son comparables dentro del
     * mismo arranque. bootWallMs = currentTimeMillis - elapsedRealtime es
     * estable durante todo un arranque y cambia con cada reinicio.
     */
    public static boolean mismaBoot(long bootWallPersistidaMs, long bootWallActualMs) {
        return bootWallPersistidaMs > 0
                && Math.abs(bootWallActualMs - bootWallPersistidaMs) <= BOOT_SKEW_MS;
    }

    /** Estado de la geocerca de casa: -1 desconocido, 0 fuera, 1 dentro. */
    private int dentroCasa = -1;
    /** Wall ms de la primera observación apta fuera del tramo actual; -1 = no fuera. */
    private long fueraDesdeMs = -1;
    /** Observaciones aptas DISTINTAS fuera en el tramo actual. */
    private int obsFuera = 0;
    /** Marca MONOTÓNICA (ms de elapsedRealtime) del último fix evaluado:
     *  deduplicación y orden estrictamente creciente; solo comparable
     *  dentro del mismo arranque del dispositivo. */
    private long ultimoFixMonoMs = -1;
    /** Marca monotónica de la última observación apta (detecta huecos sin
     *  depender del reloj de pared). Misma comparabilidad que arriba. */
    private long ultimaObsMonoMs = -1;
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

    public int obsFuera() {
        return obsFuera;
    }

    public long tagPerdidaDesdeMs() {
        return tagPerdidaDesdeMs;
    }

    public long ultimoFixMonoMs() {
        return ultimoFixMonoMs;
    }

    public long ultimaObsMonoMs() {
        return ultimaObsMonoMs;
    }

    /**
     * Restaura el estado persistido (arranque del servicio). Las marcas
     * monotónicas llegan ya validadas por el llamador con mismaBoot: si el
     * dispositivo se reinició desde la persistencia, deben llegar -1 (y la
     * evidencia de tramo, fueraDesdeMs/obsFuera, reiniciada), porque un
     * reinicio es un hueco no medible.
     */
    public void restaurar(int dentroCasa, long fueraDesdeMs, int obsFuera,
                          long ultimoFixMonoMs, long ultimaObsMonoMs, long tagPerdidaDesdeMs,
                          boolean exterior, long exteriorDesdeMs) {
        this.dentroCasa = dentroCasa;
        this.fueraDesdeMs = fueraDesdeMs;
        this.obsFuera = obsFuera;
        this.ultimoFixMonoMs = ultimoFixMonoMs;
        this.ultimaObsMonoMs = ultimaObsMonoMs;
        this.tagPerdidaDesdeMs = tagPerdidaDesdeMs;
        this.exterior = exterior;
        this.exteriorDesdeMs = exterior ? exteriorDesdeMs : -1;
    }

    private void limpiarEvidenciaFuera() {
        fueraDesdeMs = -1;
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
     * @param fixMonoMs marca MONOTÓNICA (elapsedRealtime ms) del fix
     *                  evaluado. Deduplicación y orden estrictamente
     *                  creciente: un fix con marca igual o MENOR que el
     *                  último evaluado se ignora (releído o desordenado).
     *                  Se ignora con FENCE_SIN_MUESTRA/FENCE_SIN_ZONA.
     * @param nowMs     wall clock ms del tick.
     * @return true si el modo cambió en esta evaluación.
     */
    public boolean evaluar(int fence, int tag, long fixMonoMs, long nowMs) {
        boolean antes = exterior;

        // Pulsera: la pérdida tiene que estar confirmada de forma continua.
        if (tag == TAG_PERDIDA) {
            if (tagPerdidaDesdeMs < 0) tagPerdidaDesdeMs = nowMs;
        } else {
            tagPerdidaDesdeMs = -1;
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
                        fueraDesdeMs = nowMs;
                        obsFuera = 0;
                    } else if (ultimaObsMonoMs >= 0
                            && fixMonoMs - ultimaObsMonoMs > OBS_GAP_MAX_MS) {
                        // Hueco largo sin observación apta: el "sostenido" se rompe.
                        fueraDesdeMs = nowMs;
                        obsFuera = 0;
                    }
                    obsFuera++;
                    ultimaObsMonoMs = fixMonoMs;
                    // Activación: dos observaciones aptas distintas, fuera
                    // sostenido ≥ FUERA_MIN_MS y pérdida CONFIRMADA en este
                    // mismo tick (tagPerdidaDesdeMs >= 0 implica TAG_PERDIDA
                    // ahora: cualquier otro estado lo invalida arriba).
                    if (!exterior && obsFuera >= 2
                            && tagPerdidaDesdeMs >= 0
                            && nowMs - fueraDesdeMs >= FUERA_MIN_MS
                            && nowMs - tagPerdidaDesdeMs >= TAG_LOST_MS) {
                        exterior = true;
                        exteriorDesdeMs = nowMs;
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
