package org.lazarillo.familia;

/**
 * Asistente del alta (diseño v2.5 §3): cuatro preguntas con botones grandes que
 * SUGIEREN un perfil; la persona que da de alta confirma o lo cambia. La edad
 * solo orienta, no decide. Java puro, sin Android, para probarlo en la JVM.
 */
final class ProfileSuggest {
    private ProfileSuggest() {}

    static final String ESENCIAL = "esencial";
    static final String MEDIO = "medio";
    static final String AVANZADO = "avanzado";

    // Opciones de cada pregunta (índices 0/1/2):
    //   visión: 0 = bien sin gafas, 1 = con esfuerzo, 2 = no
    //   tecnología: 0 = usa bien WhatsApp/cámara, 1 = algo, 2 = nunca
    //   listas: 0 = se maneja con listas y deslizar, 1 = a veces, 2 = no
    static final String[] VISION = {"Sí", "Con esfuerzo", "No"};
    static final String[] TECH = {"Sí", "Algo", "Nunca"};
    static final String[] LISTS = {"Sí", "A veces", "No"};

    /**
     * Puntuación de soltura 0-6 (dos puntos por respuesta "bien"). 5-6 → Avanzado,
     * 3-4 → Medio, 0-2 → Esencial. Si nunca ha usado WhatsApp/cámara y no se
     * maneja con listas, Esencial aunque la visión sea buena. Con 85+ años la
     * sugerencia no pasa de Medio (la edad orienta, no decide).
     */
    static String suggest(int vision, int tech, int lists, int age) {
        if (tech == 2 && lists == 2) return ESENCIAL;
        int score = (2 - vision) + (2 - tech) + (2 - lists);
        String out = score >= 5 ? AVANZADO : score >= 3 ? MEDIO : ESENCIAL;
        if (age >= 85 && AVANZADO.equals(out)) return MEDIO;
        return out;
    }

    /** Descripción corta de lo que ve el mayor en cada perfil (para la app de Familia). */
    static String description(String profile) {
        switch (profile) {
            case MEDIO:
                return "Teléfono, Fotos, Cámara, Radio, WhatsApp y Mensajes. Dos columnas, letra grande.";
            case AVANZADO:
                return "Todo lo de Medio más Banco, Mapas y «Más apps» (solo las que permita la familia)."
                        + " Tres columnas.";
            default:
                return "Teléfono, Fotos y Radio. Una columna, letra máxima, un solo toque.";
        }
    }

    static String displayName(String profile) {
        switch (profile) {
            case MEDIO: return "Medio";
            case AVANZADO: return "Avanzado";
            default: return "Esencial";
        }
    }
}
