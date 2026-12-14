package org.lazarillo.os;

/**
 * Times the way people say them in Spain, for the voice and next to the big digits:
 * 8:30 -> "las ocho y media de la mañana", 13:00 -> "la una de la tarde",
 * 20:45 -> "las nueve menos cuarto de la noche". Never "veinte treinta".
 */
final class SpokenTime {
    private static final String[] HOURS = {
            "doce", "una", "dos", "tres", "cuatro", "cinco", "seis",
            "siete", "ocho", "nueve", "diez", "once"
    };

    private SpokenTime() {}

    /** "las ocho y media de la mañana" for (8, 30); h 0..23, m 0..59. */
    static String of(int h, int m) {
        // Italiano (AbueloOS 3.4.1): "le otto e mezza di mattina".
        if (Language.italian()) return ItalianTime.time(h, m, false);
        int shownHour = h;
        String minutes;
        if (m == 0) {
            minutes = "";
        } else if (m == 15) {
            minutes = " y cuarto";
        } else if (m == 30) {
            minutes = " y media";
        } else if (m == 45) {
            minutes = " menos cuarto";
            shownHour = (h + 1) % 24;
        } else {
            minutes = " y " + m; // the voice reads the number ("y veinte")
        }
        int h12 = shownHour % 12;
        String hour = h12 == 1 ? "la una" : "las " + HOURS[h12];
        return hour + minutes + " " + dayPeriod(shownHour);
    }

    /** "de la madrugada", "de la mañana", "del mediodía", "de la tarde" or "de la noche". */
    static String dayPeriod(int h) {
        if (Language.italian()) {
            if (h >= 1 && h < 6) return "di notte";
            if (h >= 6 && h < 12) return "di mattina";
            if (h == 12) return "a mezzogiorno";
            if (h >= 13 && h < 21) return "di pomeriggio";
            return "di sera";
        }
        if (h >= 1 && h < 6) return "de la madrugada";
        if (h >= 6 && h < 12) return "de la mañana";
        if (h == 12) return "del mediodía";
        if (h >= 13 && h < 21) return "de la tarde";
        return "de la noche";
    }
}
