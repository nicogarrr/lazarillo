/*
 * Adaptado de AbueloOS (htsecurity/movil-abuelos) v0.3.0, commit 0f4425b,
 * bajo licencia MIT. Copyright (c) 2026 AbueloOS contributors.
 * Ver NOTICE y LICENSES/AbueloOS-MIT.txt. Adaptado a LazarilloOs: sin canal
 * de órdenes firmadas (elder_commands no existe aquí); los mínimos llegan
 * por elder_volume_settings con RLS (migración 026) y esto es solo la
 * lógica pura de aplicarlos.
 */
package org.lazarillo.os;

/**
 * Volumen mínimo remoto: lógica pura, sin Android, para poder probarla en
 * JVM (RemoteVolumeTest). Quien toca AudioManager es LazarilloCoreService;
 * quien habla con la nube, FamilySyncClient; el estado persistido vive en
 * LazarilloStore. Contrato: docs/VOLUMEN_REMOTO.md.
 *
 * Reglas (mejoras LazarilloOs sobre AbueloOS):
 * - Suelo de emergencia no negociable: timbre >= 50 %, llamadas >= 40 %,
 *   radio/voz >= 30 % (los suelos ya reforzados en VolumeLevels en la PR1;
 *   upstream era 30/30/10). La alarma/SOS va siempre al 100 %.
 * - Una fila bajo el suelo se rechaza entera con motivo, nunca se recorta
 *   en silencio; se conserva el último estado bueno conocido.
 * - Solo se sube: la persona puede subir cualquier grupo y ninguna
 *   comprobación lo baja. La única bajada es la aplicación exacta de unos
 *   mínimos nuevos de la familia, una sola vez, y nunca bajo el suelo.
 * - En silencio temporal (iglesia/clínica/1 h) los mínimos nuevos esperan;
 *   al expirar se aplican. El silencio no genera avisos de forzado.
 * - Forzado: un grupo por debajo de su mínimo fuera de silencio se restaura
 *   y genera UN aviso a la familia por grupo y día (contador si se repite).
 */
final class RemoteVolume {
    private RemoteVolume() {}

    /** Grupos, en el mismo orden que VolumeArgs en la app familia. */
    static final int RING = 0;
    static final int CALL = 1;
    static final int MEDIA = 2;
    static final int GROUPS = 3;

    static final String[] GROUP_KEYS = {"ring", "call", "media"};
    static final String[] GROUP_NAMES = {"el timbre", "las llamadas", "la radio y voz"};

    /** Suelo de emergencia por grupo: constantes, no configurables por la familia. */
    static int emergencyFloor(int group) {
        return group == RING ? VolumeLevels.RING_FLOOR_PCT
                : group == CALL ? VolumeLevels.CALL_FLOOR_PCT
                : VolumeLevels.MEDIA_FLOOR_PCT;
    }

    /** Mínimo efectivo: nunca por debajo del suelo; sin mínimos, todo al 100. */
    static VolumeLevels effective(VolumeLevels levels) {
        if (levels == null) return VolumeLevels.DEFAULTS;
        VolumeLevels ok = VolumeLevels.of(
                Math.max(levels.ring, VolumeLevels.RING_FLOOR_PCT),
                Math.max(levels.call, VolumeLevels.CALL_FLOOR_PCT),
                Math.max(levels.media, VolumeLevels.MEDIA_FLOOR_PCT));
        return ok != null ? ok : VolumeLevels.DEFAULTS;
    }

    static int minimumOf(VolumeLevels levels, int group) {
        VolumeLevels e = effective(levels);
        return group == RING ? e.ring : group == CALL ? e.call : e.media;
    }

    /** Resultado de leer una fila de elder_volume_settings. */
    static final class Row {
        final VolumeLevels levels; // null si la fila se rechaza
        final String error;        // motivo en lenguaje llano, o null
        final boolean isNew;       // updated_at más nuevo que lo ya aplicado

        private Row(VolumeLevels levels, String error, boolean isNew) {
            this.levels = levels;
            this.error = error;
            this.isNew = isNew;
        }
    }

    /**
     * Lee los tres porcentajes de la nube. Fail-closed: cualquier valor bajo
     * el suelo, fuera de paso o imposible rechaza la fila entera (el móvil
     * conserva sus mínimos anteriores); la migración 026 ya lo impide en
     * SQL, esto es la segunda capa por si la fila viene de otro sitio.
     */
    static Row fromRow(int ring, int call, int media, long updatedAtMs, long lastSeenMs) {
        VolumeLevels parsed = VolumeLevels.of(ring, call, media);
        if (parsed == null) {
            String why = VolumeLevels.parse(
                    "{\"ring\":" + ring + ",\"call\":" + call + ",\"media\":" + media + "}").error;
            return new Row(null, why, false);
        }
        return new Row(parsed, null, updatedAtMs > lastSeenMs);
    }

    /** Qué hacer en una comprobación de volumen. */
    static final class Plan {
        final boolean applyExact;   // poner los mínimos tal cual, una vez
        final boolean raiseOnly;    // solo subir lo que esté bajo el mínimo
        final boolean pendingAfter; // sigue pendiente (silencio o sin aplicar)
        final boolean[] forced;     // grupos bajo el mínimo que hay que restaurar y avisar

        private Plan(boolean applyExact, boolean raiseOnly, boolean pendingAfter, boolean[] forced) {
            this.applyExact = applyExact;
            this.raiseOnly = raiseOnly;
            this.pendingAfter = pendingAfter;
            this.forced = forced;
        }
    }

    /**
     * Decide una comprobación. currentPct: porcentaje actual de cada grupo
     * (el más bajo de sus streams), o -1 si no se pudo leer (no se inventa
     * un forzado sin evidencia).
     */
    static Plan plan(VolumeLevels levels, boolean quiet, boolean applyPending, int[] currentPct) {
        boolean[] forced = new boolean[GROUPS];
        if (quiet) {
            // Silencio temporal vigente: ni aplicar ni avisar; al expirar se
            // reaplica y, si algo quedó bajo el mínimo, contará como forzado.
            return new Plan(false, false, applyPending, forced);
        }
        if (applyPending) {
            // Mínimos nuevos de la familia: aplicación exacta una vez (puede
            // bajar un grupo que estaba por encima, nunca bajo el suelo).
            // No es un forzado de la persona: no genera aviso.
            return new Plan(true, true, false, forced);
        }
        for (int g = 0; g < GROUPS; g++) {
            int cur = currentPct != null && g < currentPct.length ? currentPct[g] : -1;
            forced[g] = cur >= 0 && cur < minimumOf(levels, g);
        }
        return new Plan(false, true, false, forced);
    }

    /** Clave de idempotencia del aviso: un aviso por grupo y día. */
    static String noticeKey(int group, String dayIso) {
        return "forced:" + GROUP_KEYS[group] + ":" + dayIso;
    }

    /** Texto del aviso a la familia: grupo y qué pasó, sin más contenido. */
    static String forcedText(int group) {
        return "El volumen de " + GROUP_NAMES[group]
                + " estaba por debajo del mínimo y lo hemos vuelto a subir.";
    }

    /** Porcentaje de un stream (0..100) desde su índice; -1 si no se sabe. */
    static int pctOf(int index, int maxIndex) {
        if (maxIndex <= 0 || index < 0) return -1;
        return Math.min(100, Math.round(100f * index / maxIndex));
    }
}
