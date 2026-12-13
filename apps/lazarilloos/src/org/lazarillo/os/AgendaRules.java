/*
 * Adaptado de AbueloOS v0.3.0 (htsecurity/movil-abuelos, commit 0f4425b,
 * MIT; ver NOTICE) al modelo Lazarillo: sin firma HMAC con clave anon,
 * la autorización la da el RLS multifamilia (migración 023).
 */
package org.lazarillo.os;

import java.util.Locale;
import java.util.regex.Pattern;

/**
 * Reglas puras de la agenda (citas, cumpleaños y visitas): texto seguro
 * (sin enlaces ni teléfonos, para que un aviso no sea un vector de estafa),
 * avisos la víspera y el mismo día, y escalado si la mayor no confirma.
 * La misma regla de texto vive en el CHECK de la migración 023.
 */
final class AgendaRules {

    static final int MAX_TITLE_CHARS = 80;
    static final int MAX_PLACE_CHARS = 80;
    /** Sin confirmar 2 h después del aviso del mismo día, se avisa a la familia. */
    static final int ACK_ESCALATE_AFTER_MIN = 120;

    private static final Pattern LINK = Pattern.compile(
            "(?i)(https?://|www\\.|\\b[a-z0-9-]+\\.(com|es|net|org|info|io|xyz|top)\\b)");
    private static final Pattern PHONE = Pattern.compile("(\\+?\\d[\\s.-]?){7,}\\d");

    private AgendaRules() {}

    /** Motivo de rechazo en español, o null si el texto es válido para la agenda. */
    static String textProblem(String title, String place) {
        if (title == null || title.trim().isEmpty()) return "Falta qué es la cita.";
        if (title.trim().length() > MAX_TITLE_CHARS) return "El título es demasiado largo.";
        if (place != null && place.trim().length() > MAX_PLACE_CHARS) {
            return "El lugar es demasiado largo.";
        }
        String all = (title + " " + (place == null ? "" : place)).toLowerCase(Locale.ROOT);
        if (LINK.matcher(all).find()) return "La agenda no admite enlaces.";
        if (PHONE.matcher(all).find()) return "La agenda no admite números de teléfono.";
        return null;
    }

    enum Notice { NONE, EVE, DAY, ESCALATE_FAMILY }

    /**
     * Qué aviso toca. minutesUntilEvent: minutos hasta la cita (negativo =
     * ya pasó). La víspera se avisa entre 12 y 36 h antes; el mismo día,
     * entre 0 y 12 h antes; sin confirmar 2 h tras el aviso del día (es
     * decir, ya pasada la hora si no confirmó), se escala una vez.
     */
    static Notice noticeDue(int minutesUntilEvent, boolean acked, boolean alreadyEscalated) {
        if (acked) return Notice.NONE;
        if (minutesUntilEvent >= 12 * 60 && minutesUntilEvent <= 36 * 60) return Notice.EVE;
        if (minutesUntilEvent >= 0 && minutesUntilEvent < 12 * 60) return Notice.DAY;
        if (minutesUntilEvent < 0 && minutesUntilEvent >= -ACK_ESCALATE_AFTER_MIN * 3
                && !alreadyEscalated) {
            return Notice.ESCALATE_FAMILY;
        }
        return Notice.NONE;
    }
}
