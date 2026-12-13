/*
 * Adaptado de AbueloOS (htsecurity/movil-abuelos) v0.3.0, commit 0f4425b,
 * bajo licencia MIT. Copyright (c) 2026 AbueloOS contributors.
 * Ver NOTICE y LICENSES/AbueloOS-MIT.txt. Adaptado a LazarilloOs: sin canal
 * de órdenes firmadas; la tarjeta escribe elder_volume_settings con RLS
 * (migración 026, solo admin) usando las reglas puras de VolumeArgs (PR1).
 */
package org.lazarillo.familia;

/**
 * Tarjeta familia «Volumen mínimo» (PR3): modelo puro tras flag, sin
 * Android, probado en RemoteVolumeCardTest. La vista que la pinta es
 * StatusScreen.volumeCard; sigue tras ENABLED=false hasta aplicar la 026
 * y probar en un móvil real (orden de activación en docs/VOLUMEN_REMOTO.md),
 * y con el flag apagado nada de esto se muestra ni se envía.
 *
 * La familia elige mínimos por grupo con pasos de 10; los controles nunca
 * ofrecen valores bajo el suelo de emergencia (timbre 50, llamadas 40,
 * radio/voz 30) y el texto lo explica en una línea. Subir sigue libre en
 * el móvil del mayor: esto es un mínimo, no un nivel fijo.
 * Contrato: docs/VOLUMEN_REMOTO.md.
 */
final class RemoteVolumeCard {
    private RemoteVolumeCard() {}

    /** Flag de la tarjeta: apagado hasta aplicar la 026 y probar en un móvil real. */
    static final boolean ENABLED = false;

    static final String TITLE = "Volumen mínimo";
    static final String FLOOR_NOTE =
            "Por seguridad, el timbre no puede bajar del 50 %, las llamadas del 40 % "
                    + "ni la radio y voz del 30 %. La alarma suena siempre al máximo.";
    static final String[] GROUP_NAMES = {"Timbre y avisos", "Llamadas", "Radio y voz"};

    /** Estado editable de la tarjeta: niveles elegidos y si hay cambios sin guardar. */
    static final class State {
        final VolumeArgs.Levels current; // lo que hay en la nube (o el defecto 100)
        final VolumeArgs.Levels draft;   // lo que la familia está eligiendo

        State(VolumeArgs.Levels current, VolumeArgs.Levels draft) {
            this.current = VolumeArgs.valid(current) ? current : VolumeArgs.DEFAULT;
            this.draft = VolumeArgs.valid(draft) ? draft : this.current;
        }

        static State fromCloud(VolumeArgs.Levels cloud) {
            VolumeArgs.Levels c = VolumeArgs.valid(cloud) ? cloud : VolumeArgs.DEFAULT;
            return new State(c, c);
        }

        /** Un toque en −/+ de un grupo: paso de 10, nunca bajo el suelo. */
        State stepped(int group, int delta) {
            int next = VolumeArgs.step(group, draft.get(group), delta);
            return new State(current, draft.with(group, next));
        }

        boolean dirty() {
            return !draft.equals(current);
        }

        boolean canLower(int group) {
            return VolumeArgs.canLower(group, draft.get(group));
        }

        boolean canRaise(int group) {
            return VolumeArgs.canRaise(draft.get(group));
        }

        String summary() {
            return "Ahora: " + VolumeArgs.describe(current)
                    + (dirty() ? ". Al guardar: " + VolumeArgs.describe(draft) + "." : ".");
        }
    }

    /**
     * Cuerpo del upsert a elder_volume_settings (POST ?on_conflict=elder_id).
     * elderId va escapado como cadena JSON; los niveles ya están validados
     * por VolumeArgs (format lanza si algo bajó del suelo: fail-closed).
     */
    static String settingsPayload(String elderId, VolumeArgs.Levels levels) {
        if (!VolumeArgs.valid(levels)) {
            throw new IllegalArgumentException("volume levels out of range");
        }
        return "{\"elder_id\":\"" + escapeJson(elderId) + "\""
                + ",\"ring_pct\":" + levels.ring
                + ",\"call_pct\":" + levels.call
                + ",\"media_pct\":" + levels.media + "}";
    }

    static String settingsPath(String elderId) {
        return "elder_volume_settings?elder_id=eq." + elderId
                + "&select=ring_pct,call_pct,media_pct,updated_at";
    }

    static String noticesPath(String elderId) {
        return "elder_volume_notices?elder_id=eq." + elderId
                + "&select=kind,grp,day,count,detail&order=day.desc&limit=20";
    }

    /** Lee una fila de settings ya parseada a enteros; null si no es válida. */
    static VolumeArgs.Levels levelsFromRow(int ring, int call, int media) {
        VolumeArgs.Levels l = new VolumeArgs.Levels(ring, call, media);
        return VolumeArgs.valid(l) ? l : null;
    }

    /** Aviso de forzado en lenguaje llano para la familia. */
    static String forcedNoticeText(String grp, int count) {
        String what = "ring".equals(grp) ? "el timbre"
                : "call".equals(grp) ? "las llamadas"
                : "media".equals(grp) ? "la radio y voz" : "el volumen";
        String base = "El volumen de " + what
                + " estaba por debajo del mínimo y lo hemos vuelto a subir";
        return count > 1 ? base + " (" + count + " veces hoy)." : base + ".";
    }

    private static String escapeJson(String s) {
        if (s == null) return "";
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
