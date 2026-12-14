package org.lazarillo.os;

import java.util.Locale;

/**
 * Pictogramas opcionales de Inicio (AbueloOS 3.4, htsecurity/movil-abuelos,
 * MIT, © 2026 AbueloOS contributors; adaptado a org.lazarillo.os).
 *
 * Modo alternativo a las ilustraciones fotorealistas: un símbolo simple de
 * línea por ficha y la palabra en minúsculas con inicial mayúscula
 * («Llamar», «Fotos»), para mayores a los que la foto y las MAYÚSCULAS les
 * cuestan más que un pictograma y la letra de siempre. APAGADO por defecto
 * en todo dispositivo (también en los ya desplegados): solo lo enciende la
 * familia en el panel con PIN (LazarilloStore.plainLabelsEnabled).
 *
 * Java puro salvo las constantes R: se prueba en la JVM sin emulador.
 * AYUDA/SOS nunca se pasa a minúsculas: es la ficha de seguridad y debe
 * seguir destacando igual en los dos modos (regla fija de LazarilloOs).
 */
final class Pictograms {
    private Pictograms() {}

    private static final Locale SPANISH = new Locale("es", "ES");

    /**
     * Palabra de la ficha en modo pictogramas. Las marcas conservan su
     * grafía (WhatsApp, YouTube); AYUDA se queda en mayúsculas; el resto,
     * inicial mayúscula y demás en minúsculas («MI BANCO» -> «Mi banco»,
     * «CÁMARA» -> «Cámara», «MÁS APPS» -> «Más apps»).
     */
    static String plainLabel(String key, String label) {
        if (label == null || label.isEmpty()) return label == null ? "" : label;
        if ("sos".equals(key)) return label;
        if ("whatsapp".equals(key)) return "WhatsApp";
        if ("youtube".equals(key)) return "YouTube";
        String lower = label.toLowerCase(SPANISH);
        return lower.substring(0, 1).toUpperCase(SPANISH) + lower.substring(1);
    }

    /**
     * Pictograma de cada ficha, o 0 si no hay uno claro (entonces TileView
     * conserva la ilustración/icono de siempre: nunca una ficha sin dibujo).
     * Los simple_* / ic_*_line son los de AbueloOS 3.4; ic_call,
     * ic_photo_camera, ic_sms, ic_schedule e ic_warning ya existían en
     * AbueloOS v0.3.0 y aquí hacen falta porque LazarilloOs no los tenía.
     */
    static int symbolRes(String key) {
        if (key == null) return 0;
        switch (key) {
            case "phone":
            case "teleasistencia":
                return R.drawable.ic_call;
            case "photos":
                return R.drawable.simple_photo;
            case "camera":
                return R.drawable.ic_photo_camera;
            case "radio":
                return R.drawable.simple_radio;
            case "whatsapp":
                return R.drawable.ic_chat_line;
            case "messages":
                return R.drawable.ic_sms;
            case "bank":
                return R.drawable.simple_bank;
            case "maps":
                return R.drawable.ic_place_line;
            case "more_apps":
            case "more_page":
                return R.drawable.simple_grid;
            case "internet":
                return R.drawable.simple_globe;
            case "youtube":
                return R.drawable.simple_play;
            case "alarm":
                return R.drawable.ic_schedule;
            case "sos":
                return R.drawable.ic_warning;
            default:
                return 0;
        }
    }
}
