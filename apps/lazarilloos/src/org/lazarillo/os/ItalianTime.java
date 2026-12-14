package org.lazarillo.os;

// Adaptado de AbueloOS 3.4.1 (htsecurity/movil-abuelos, MIT;
// ver LICENSES/AbueloOS-MIT.txt).


import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

/** Spoken Italian. Keep the requested day and actual wall-clock time, including around midnight. */
final class ItalianTime {
    private ItalianTime() {}
    private static final String[] NUMBERS = {"zero","uno","due","tre","quattro","cinque","sei","sette",
            "otto","nove","dieci","undici","dodici","tredici","quattordici","quindici","sedici","diciassette",
            "diciotto","diciannove","venti","ventuno","ventidue","ventitré","ventiquattro","venticinque",
            "ventisei","ventisette","ventotto","ventinove","trenta"};

    static String number(int n) { return n >= 0 && n < NUMBERS.length ? NUMBERS[n] : Integer.toString(n); }

    static String time(int hour, int minute, boolean at) {
        int shown = (hour + (minute > 30 ? 1 : 0)) % 24;
        int n = shown % 12;
        String t = shown == 0 ? (at ? "a mezzanotte" : "mezzanotte")
                : shown == 12 ? (at ? "a mezzogiorno" : "mezzogiorno")
                : n == 1 ? (at ? "all’una" : "l’una") : (at ? "alle " : "le ") + number(n);
        if (minute == 15) t += " e un quarto";
        else if (minute == 30) t += " e mezza";
        else if (minute == 45) t += " meno un quarto";
        else if (minute != 0) {
            int m = minute < 30 ? minute : 60 - minute;
            t += (minute < 30 ? " e " : " meno ") + (m == 1 ? "un minuto" : number(m));
        }
        if (n == 0) return t;
        return t + (shown < 6 ? " di notte" : shown < 12 ? " di mattina"
                : shown < 18 ? " del pomeriggio" : " di sera");
    }

    static String sentence(int hour, int minute) {
        String t = time(hour, minute, false);
        return (t.startsWith("le ") ? "Sono " : "È ") + t + ".";
    }

    static String date(LocalDate day) {
        return "Oggi è " + day.format(DateTimeFormatter.ofPattern("EEEE d MMMM yyyy", Locale.ITALY)) + ".";
    }

    static String part(int hour) {
        if (hour < 6 || hour >= 23) return "NOTTE";
        if (hour < 12) return "MATTINA";
        if (hour == 12) return "MEZZOGIORNO";
        return hour < 18 ? "POMERIGGIO" : "SERA";
    }

    static String remaining(long minutes) {
        if (minutes < 1) return "";
        long m = minutes < 10 ? minutes : Math.round(minutes / 5.0) * 5;
        if (m < 60) return m == 1 ? "Manca un minuto." : "Mancano " + m + " minuti.";
        long hours = m / 60;
        long rest = m % 60;
        return (hours == 1 ? "Manca un’ora" : "Mancano " + hours + " ore")
                + (rest == 0 ? "" : rest == 30 ? " e mezza" : " e " + rest + " minuti") + ".";
    }
}
