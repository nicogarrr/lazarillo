/*
 * Mejora LazarilloOs sobre la importación de AbueloOS v0.3.0
 * (htsecurity/movil-abuelos, commit 0f4425b, MIT; ver NOTICE).
 * Reglas puras en VolumeLevels (PR1); canal nube en la migración 022.
 */
package org.lazarillo.os;

/**
 * Volumen mínimo remoto elegido por la familia, sin impedir subirlo.
 * Decide sin tipos Android si un nivel pedido se acepta (suelos de
 * emergencia LazarilloOs: timbre 50 %, llamadas 40 %, radio/voz 30 %),
 * si hay que reaplicarlo porque algo lo bajó del mínimo y si eso cuenta
 * como «forzado» para avisar a la familia (una vez por ventana).
 */
final class RemoteVolumePolicy {

    /** No avisar a la familia más de una vez por hora por bajadas forzadas. */
    static final long FORCED_NOTICE_COOLDOWN_MS = 60L * 60_000L;

    private RemoteVolumePolicy() {}

    /** Niveles aceptables o null: múltiplos de 10 y nunca bajo el suelo de emergencia. */
    static VolumeLevels accept(int ring, int call, int media) {
        return VolumeLevels.of(ring, call, media);
    }

    /** True si algún grupo está por debajo de su mínimo familiar (hay que subirlo). */
    static boolean belowMinimum(VolumeLevels minimum, int ringPct, int callPct, int mediaPct) {
        return ringPct < minimum.ring || callPct < minimum.call || mediaPct < minimum.media;
    }

    /**
     * True si toca avisar a la familia de que el volumen se forzó por debajo
     * del mínimo: estaba por debajo y no se avisó dentro de la ventana.
     * Subirlo por encima del mínimo nunca avisa: la mayor manda hacia arriba.
     */
    static boolean shouldNotifyFamily(VolumeLevels minimum, int ringPct, int callPct,
                                      int mediaPct, long lastNoticeMs, long nowMs) {
        if (!belowMinimum(minimum, ringPct, callPct, mediaPct)) return false;
        return lastNoticeMs <= 0 || nowMs - lastNoticeMs >= FORCED_NOTICE_COOLDOWN_MS;
    }
}
