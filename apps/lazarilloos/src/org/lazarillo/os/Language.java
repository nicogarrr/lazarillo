package org.lazarillo.os;

import java.util.Locale;

/**
 * Idioma de las reglas puras de voz e intenciones. Adaptado de AbueloOS
 * 3.4.1 (htsecurity/movil-abuelos, MIT; ver LICENSES/AbueloOS-MIT.txt):
 * italiano si el teléfono está en italiano, español de respaldo en
 * cualquier otro caso.
 *
 * <p>AbueloOS lo fija desde su clase Application leyendo un recurso
 * (AppText). LazarilloOS no declara Application en el manifest, así que
 * aquí el respaldo es la locale del sistema y {@link VoiceSpeaker} lo
 * afina con la locale que Android resolvió para la app (incluida la
 * preferencia por-app de Android 13+) cada vez que habla.
 */
final class Language {
    private static final Locale SPAIN = new Locale("es", "ES");
    private static volatile Locale selected;

    private Language() {}

    /** "it" selecciona italiano; cualquier otra cosa, español. null vuelve al sistema. */
    static void select(String code) {
        selected = code == null ? null : "it".equals(code) ? Locale.ITALY : SPAIN;
    }

    /** Locale resuelta por Android para la app; solo italiano o español. */
    static void select(Locale locale) {
        if (locale != null) select(locale.getLanguage());
    }

    static Locale locale() {
        Locale current = selected;
        if (current != null) return current;
        return "it".equals(Locale.getDefault().getLanguage()) ? Locale.ITALY : SPAIN;
    }

    static boolean italian() { return locale().equals(Locale.ITALY); }

    static String pick(String es, String it) { return italian() ? it : es; }
}
