package org.lazarillo.os;

/**
 * Detector de caídas por acelerómetro (función D de las capturas de X,
 * 9 dic 2026). DECLARA candidatos; NUNCA confirma una caída: el AlertEngine
 * recibe "fall_candidate" con certeza CANDIDATO y las etiquetas honestas de
 * siempre (SIMULADO, sin validación clínica). La regla dura queda intacta:
 * el motor no infiere nada; esta clase solo declara lo que midió el sensor.
 *
 * Secuencia clásica de tres fases:
 *   QUIET → caída libre (|a| por debajo de caidaLibreMaxG durante al menos
 *   caidaLibreMinMs) → impacto (|a| por encima de impactoMinG dentro de
 *   impactoVentanaMs) → inmovilidad (|a| dentro de la banda de reposo
 *   durante inmovilidadMs) → DECLARA CANDIDATO.
 * Cualquier desvío de lo previsto vuelve a QUIET sin declarar (un golpe en
 * la mesa no es una caída, y levantarse enseguida tampoco). Tras declarar,
 * si el movimiento se reanuda (|a| fuera de la banda de reposo durante
 * reanudacionMs) emite REANUDADO (el móvil manda "fall_normal").
 *
 * El tiempo se inyecta en ms (monótono, el del propio SensorEvent): la clase
 * es Java puro y se prueba sin Android.
 */
public final class FallDetectorCore {

    public enum Resultado { NADA, CANDIDATO, REANUDADO }

    private enum Fase { QUIET, CAIENDO, INMOVIL, DECLARADO }

    /** Gravedad estándar en m/s²; las muestras llegan en m/s². */
    public static final float G = 9.81f;

    private final float caidaLibreMaxG;
    private final long caidaLibreMinMs;
    private final float impactoMinG;
    private final long impactoVentanaMs;
    private final float reposoBandaG;
    private final long inmovilidadMs;
    private final long reanudacionMs;

    private Fase fase = Fase.QUIET;
    private long caidaLibreDesde = -1;
    private long faseDesde = -1;
    private long movimientoDesde = -1;

    public FallDetectorCore() {
        this(0.6f, 120, 3.0f, 1500, 0.35f, 8000, 1000);
    }

    FallDetectorCore(float caidaLibreMaxG, long caidaLibreMinMs, float impactoMinG,
                     long impactoVentanaMs, float reposoBandaG, long inmovilidadMs,
                     long reanudacionMs) {
        this.caidaLibreMaxG = caidaLibreMaxG;
        this.caidaLibreMinMs = caidaLibreMinMs;
        this.impactoMinG = impactoMinG;
        this.impactoVentanaMs = impactoVentanaMs;
        this.reposoBandaG = reposoBandaG;
        this.inmovilidadMs = inmovilidadMs;
        this.reanudacionMs = reanudacionMs;
    }

    private boolean enReposo(float g) {
        return Math.abs(g - 1f) <= reposoBandaG;
    }

    /** Traga una muestra (tMs monótono, x/y/z en m/s²); devuelve lo declarado. */
    public synchronized Resultado muestra(long tMs, float x, float y, float z) {
        float g = (float) Math.sqrt(x * x + y * y + z * z) / G;
        switch (fase) {
            case QUIET:
                if (g < caidaLibreMaxG) {
                    fase = Fase.CAIENDO;
                    caidaLibreDesde = tMs;
                }
                return Resultado.NADA;
            case CAIENDO:
                if (g >= impactoMinG
                        && tMs - caidaLibreDesde >= caidaLibreMinMs
                        && tMs - caidaLibreDesde <= impactoVentanaMs) {
                    fase = Fase.INMOVIL;
                    faseDesde = tMs;
                    return Resultado.NADA;
                }
                if (g >= caidaLibreMaxG || tMs - caidaLibreDesde > impactoVentanaMs) {
                    // La caída libre se acabó sin impacto claro, o duró
                    // demasiado: no era una caída.
                    fase = Fase.QUIET;
                }
                return Resultado.NADA;
            case INMOVIL:
                if (!enReposo(g)) {
                    // Se movió durante la ventana: se levantó por sí mismo.
                    fase = Fase.QUIET;
                    return Resultado.NADA;
                }
                if (tMs - faseDesde >= inmovilidadMs) {
                    fase = Fase.DECLARADO;
                    movimientoDesde = -1;
                    return Resultado.CANDIDATO;
                }
                return Resultado.NADA;
            case DECLARADO:
                if (enReposo(g)) {
                    movimientoDesde = -1;
                    return Resultado.NADA;
                }
                if (movimientoDesde < 0) {
                    movimientoDesde = tMs;
                    return Resultado.NADA;
                }
                if (tMs - movimientoDesde >= reanudacionMs) {
                    fase = Fase.QUIET;
                    movimientoDesde = -1;
                    return Resultado.REANUDADO;
                }
                return Resultado.NADA;
            default:
                return Resultado.NADA;
        }
    }
}
