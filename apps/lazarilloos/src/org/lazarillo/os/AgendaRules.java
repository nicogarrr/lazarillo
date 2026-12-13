/*
 * Adaptado de AbueloOS v0.3.0 (htsecurity/movil-abuelos, commit 0f4425b,
 * MIT; ver NOTICE) al modelo Lazarillo: sin firma HMAC con clave anon,
 * la autorización la da el RLS multifamilia (migración 023).
 * La regla de texto es la misma que aplica la base (023) y la app de
 * familia (AgendaCore): título y lugar de 40 caracteres como máximo
 * (docs/AGENDA.md §5). Antes este fichero admitía 80: una cita que el
 * quiosco aceptaba la rechazaba la nube. 40 en los tres sitios.
 */
package org.lazarillo.os;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/**
 * Reglas puras de la agenda en el móvil del mayor (docs/AGENDA.md §5-§8):
 * texto seguro (sin enlaces ni teléfonos), qué avisos tocan (víspera
 * 20:00 y el mismo día con la antelación elegida), noche sin voz,
 * reintentos acotados (+10/+30, máximo 3 locuciones) y confirmación por
 * voz de conjunto cerrado. Sin tipos Android: se prueba en la JVM
 * (AgendaRulesTest). Nada de esto se ejecuta con el flag de agenda
 * apagado (AgendaStore, apagado por defecto).
 */
final class AgendaRules {

    private AgendaRules() {}

    /** Coherente con el CHECK de la 023 y con AgendaCore (familia): 40. */
    static final int MAX_TITLE_CHARS = 40;
    static final int MAX_PLACE_CHARS = 40;
    static final int[] LEAD_CHOICES = {15, 30, 60, 120, 180};
    static final String[] REPEATS = {"none", "weekly", "yearly"};

    static final LocalTime EVE_FIRE = LocalTime.of(20, 0);
    static final LocalTime EVE_EXPIRES = LocalTime.of(22, 0);
    static final LocalTime ALL_DAY_FIRE = LocalTime.of(10, 0);
    static final LocalTime ALL_DAY_EXPIRES = LocalTime.of(13, 0);
    /** Noche 22:00-07:00: sin voz salvo aviso de una cita nocturna (§7). */
    static final LocalTime NIGHT_START = LocalTime.of(22, 0);
    static final LocalTime NIGHT_END = LocalTime.of(7, 0);
    static final int MAX_SPOKEN_ATTEMPTS = 3;
    static final int[] RETRY_AFTER_MIN = {10, 30};

    /** Una cita activa tal como la devuelve elder_events (023). */
    static final class Event {
        String id = "";
        String title = "";
        String place = "";
        String dateIso = "";
        /** Hora de pared HH:MM, o null = todo el día. */
        String timeHm;
        String repeat = "none";
        boolean remindDayBefore = true;
        boolean remindSameDay = true;
        int leadMinutes = 60;
        long versionAt;
        String scheduleChangedAt = "";

        Event copy() {
            Event e = new Event();
            e.id = id; e.title = title; e.place = place;
            e.dateIso = dateIso; e.timeHm = timeHm; e.repeat = repeat;
            e.remindDayBefore = remindDayBefore; e.remindSameDay = remindSameDay;
            e.leadMinutes = leadMinutes; e.versionAt = versionAt;
            e.scheduleChangedAt = scheduleChangedAt;
            return e;
        }

        /** Dos citas idénticas son una tarjeta; los acks van a las dos (§7). */
        String identicalKey(String occurrenceIso) {
            return occurrenceIso + "|" + (timeHm == null ? "" : timeHm)
                    + "|" + title.trim().toLowerCase(Locale.ROOT)
                    + "|" + place.trim().toLowerCase(Locale.ROOT);
        }
    }

    enum NoticeKind { EVE, DAY }

    /** Una ventana de aviso: qué cita, qué día toca y cuándo sale/caduca. */
    static final class NoticeWindow {
        final Event event;
        final LocalDate occurrence;
        final NoticeKind kind;
        final LocalDateTime fireAt;
        final LocalDateTime expiresAt;

        NoticeWindow(Event event, LocalDate occurrence, NoticeKind kind,
                     LocalDateTime fireAt, LocalDateTime expiresAt) {
            this.event = event;
            this.occurrence = occurrence;
            this.kind = kind;
            this.fireAt = fireAt;
            this.expiresAt = expiresAt;
        }

        boolean isDue(LocalDateTime now) {
            return !now.isBefore(fireAt) && now.isBefore(expiresAt);
        }

        String ackKey() {
            return event.id + "|" + occurrence;
        }
    }

    // ---- Identidad (§3): el id tiene que estar atado a su mayor ----

    static String bindId(String elderId, String seedUuid) {
        String seed = seedUuid == null ? "" : seedUuid.trim().toLowerCase(Locale.ROOT);
        if (seed.length() != 36) throw new IllegalArgumentException("uuid no válido");
        String rest = seed.substring(19);
        String h = sha256Hex((elderId == null ? "" : elderId) + "/" + rest);
        return h.substring(0, 8) + "-" + h.substring(8, 12) + "-" + h.substring(12, 16)
                + seed.substring(18);
    }

    static boolean idBoundTo(String elderId, String id) {
        try {
            return id != null && bindId(elderId, id).equals(id.trim().toLowerCase(Locale.ROOT));
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    private static String sha256Hex(String s) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(s.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(digest.length * 2);
            for (byte b : digest) sb.append(String.format(Locale.ROOT, "%02x", b & 0xff));
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException("SHA-256 no disponible", e);
        }
    }

    // ---- Regla de texto (§5, idéntica a AgendaCore y al CHECK de la 023) ----

    private static final String TLD = "(com|net|org|es|info|xyz|top|ly|me|io|eu|gd|co|cc|tk|ws"
            + "|biz|pro|click|link|online|site|app|shop|store|live|vip|bank|cat|gal|eus|fr"
            + "|pt|uk|de|it|ru|cn|us|tv|to|be|ch|nl|ml|ga|cf|gq|buzz|icu|fun|club|bit|lat"
            + "|mx|ar|cl|support|help|page|web|tech|center|services|secure|pay|cash|email"
            + "|mobi|digital|cloud|news|today|space|website)";
    private static final Pattern LINK = Pattern.compile(
            "(?i)([a-z]{2,10}://|www\\s*\\.|[a-z0-9-]\\.[a-z]{2,}/"
                    + "|[a-z0-9-]\\s*\\." + TLD + "(?![a-z0-9])"
                    + "|[a-z0-9-]\\s*\\.\\s{1,2}" + TLD + "(?![a-z0-9\\s]))");
    private static final String NOT_AFTER_DIGITS =
            "(?<![0-9])(?<![0-9][^0-9A-Za-z])"
                    + "(?<![0-9][^0-9A-Za-z][^0-9A-Za-z])"
                    + "(?<![0-9][^0-9A-Za-z][^0-9A-Za-z][^0-9A-Za-z])";
    private static final Pattern DATE_LIKE = Pattern.compile(
            NOT_AFTER_DIGITS + "((19|20)[0-9]{2}[./-](0?[1-9]|1[0-2])[./-](0?[1-9]|[12][0-9]|3[01])"
                    + "|(0?[1-9]|[12][0-9]|3[01])[./-](0?[1-9]|1[0-2])[./-]((19|20)[0-9]{2}|[0-9]{2})"
                    + "|(0?[1-9]|[12][0-9]|3[01])/(0?[1-9]|1[0-2]))(?![0-9])");
    private static final Pattern TIME_LIKE = Pattern.compile(
            NOT_AFTER_DIGITS + "([01]?[0-9]|2[0-3])[.:hH][0-5][0-9](?![0-9])");

    /** Motivo de rechazo en español, o null si título y lugar pueden ir a la agenda. */
    static String textProblem(String title, String place) {
        String t = title == null ? "" : title.trim();
        String p = place == null ? "" : place.trim();
        if (t.isEmpty()) return "Falta qué es la cita.";
        if (codePoints(t) > MAX_TITLE_CHARS) return "El título es demasiado largo (máximo 40 letras).";
        if (codePoints(p) > MAX_PLACE_CHARS) return "El lugar es demasiado largo (máximo 40 letras).";
        if (hasOddChar(t) || hasOddChar(p)) {
            return "Hay caracteres que su móvil no puede leer. Escríbelo con letras y números normales.";
        }
        // trim: sin el, el espacio de union deja «bbva. es » sin final de
        // texto y el enlace con espacios tras el punto se colaba (como AgendaCore).
        String all = normalize(t + " " + p).trim();
        if (LINK.matcher(all).find()) return "La agenda no admite enlaces.";
        if (hasPhone(all)) return "La agenda no admite números de teléfono.";
        return null;
    }

    private static int codePoints(String s) {
        return s.codePointCount(0, s.length());
    }

    private static String normalize(String s) {
        return s.replace('\u3002', '.').replace('\uFF0E', '.').replace('\uFF61', '.')
                .replace('\u00A0', ' ').replace('\u202F', ' ');
    }

    private static boolean hasOddChar(String s) {
        for (int i = 0; i < s.length();) {
            int cp = s.codePointAt(i);
            i += Character.charCount(cp);
            if (cp < 0x20 || (cp >= 0x7F && cp <= 0x9F)) return true;
            if (cp == 0x00AD || cp == 0x034F || cp == 0x061C || cp == 0x115F || cp == 0x1160
                    || cp == 0x17B4 || cp == 0x17B5 || cp == 0x180E || cp == 0x2800 || cp == 0x3164
                    || cp == 0xFEFF || cp == 0xFFA0) return true;
            if (cp >= 0x200B && cp <= 0x200F) return true;
            if (cp >= 0x2028 && cp <= 0x202E) return true;
            if (cp >= 0x2060 && cp <= 0x206F) return true;
            if (cp >= 0xFFF9 && cp <= 0xFFFB) return true;
            if (cp >= 0xE0000 && cp <= 0xE007F) return true;
            if (Character.isDigit(cp) && (cp < '0' || cp > '9')) return true;
            if (cp == 0x00B2 || cp == 0x00B3 || cp == 0x00B9) return true;
            if (cp >= 0x2460 && cp <= 0x24FF) return true;
            if (cp >= 0x1D7CE && cp <= 0x1D7FF) return true;
        }
        return false;
    }

    /** Teléfono: 9+ cifras unidas por lo que no sea una letra, sin fechas ni horas (§5). */
    static boolean hasPhone(String normalizedAll) {
        String s = TIME_LIKE.matcher(DATE_LIKE.matcher(normalizedAll).replaceAll(" # "))
                .replaceAll(" # ");
        int digits = 0;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c >= '0' && c <= '9') {
                digits++;
                if (digits >= 9) return true;
            } else if (Character.isLetter(c)) {
                digits = 0;
            }
        }
        return false;
    }

    /**
     * ¿Sabe leer su móvil esta fila entera (§6.3)? null = sí. Si no, el
     * refusal es "invalid" y la cita no se enseña ni se dice.
     */
    static String rowProblem(Event e, String elderId) {
        if (e == null) return "invalid";
        if (!idBoundTo(elderId, e.id)) return "invalid";
        if (textProblem(e.title, e.place) != null) return "invalid";
        if (parseDate(e.dateIso) == null) return "invalid";
        if (e.timeHm != null && !e.timeHm.matches("([01][0-9]|2[0-3]):[0-5][0-9]")) {
            return "invalid";
        }
        boolean repeatOk = false;
        for (String r : REPEATS) repeatOk |= r.equals(e.repeat);
        if (!repeatOk) return "invalid";
        boolean leadOk = false;
        for (int lead : LEAD_CHOICES) leadOk |= lead == e.leadMinutes;
        if (!leadOk) return "invalid";
        if (e.versionAt <= 0) return "invalid";
        return null;
    }

    /** HH:MM de un event_time de PostgREST («10:00:00»), o null si es todo el día. */
    static String timeHmFromRow(String eventTime) {
        if (eventTime == null || eventTime.isEmpty() || "null".equals(eventTime)) return null;
        String hm = eventTime.length() >= 5 ? eventTime.substring(0, 5) : eventTime;
        return hm.matches("([01][0-9]|2[0-3]):[0-5][0-9]") ? hm : null;
    }

    // ---- Fechas ----

    static LocalDate parseDate(String iso) {
        if (iso == null) return null;
        try {
            return LocalDate.parse(iso.trim());
        } catch (Exception ex) {
            return null;
        }
    }

    static LocalTime parseTime(String hm) {
        if (hm == null || !hm.matches("([01][0-9]|2[0-3]):[0-5][0-9]")) return null;
        return LocalTime.of(Integer.parseInt(hm.substring(0, 2)),
                Integer.parseInt(hm.substring(3, 5)));
    }

    static LocalDate occurrenceOnOrAfter(Event e, LocalDate from) {
        LocalDate start = parseDate(e.dateIso);
        if (start == null || from == null) return null;
        if (!start.isBefore(from)) return start;
        if ("weekly".equals(e.repeat)) {
            long days = from.toEpochDay() - start.toEpochDay();
            long add = ((days + 6) / 7) * 7;
            return start.plusDays(add);
        }
        if ("yearly".equals(e.repeat)) {
            LocalDate candidate = yearlyOn(start, from.getYear());
            if (candidate.isBefore(from)) candidate = yearlyOn(start, from.getYear() + 1);
            return candidate;
        }
        return null;
    }

    /** Un 29 de febrero cae el 28 en los años sin él (§3). */
    private static LocalDate yearlyOn(LocalDate start, int year) {
        int day = Math.min(start.getDayOfMonth(),
                LocalDate.of(year, start.getMonthValue(), 1).lengthOfMonth());
        return LocalDate.of(year, start.getMonthValue(), day);
    }

    // ---- Avisos (§7) ----

    static boolean isNight(LocalTime t) {
        return !t.isBefore(NIGHT_START) || t.isBefore(NIGHT_END);
    }

    /**
     * Ventanas para los días que tocan entre ayer y dentro de 8 días:
     * basta para lo que está en curso y para armar la próxima alarma.
     */
    static List<NoticeWindow> windows(Event e, LocalDate today) {
        List<NoticeWindow> out = new ArrayList<>();
        LocalDate cursor = occurrenceOnOrAfter(e, today.minusDays(1));
        for (int i = 0; cursor != null && i < 4 && !cursor.isAfter(today.plusDays(8)); i++) {
            addWindowsFor(e, cursor, out);
            cursor = occurrenceOnOrAfter(e, cursor.plusDays(1));
        }
        out.sort(Comparator.comparing(w -> w.fireAt));
        return out;
    }

    private static void addWindowsFor(Event e, LocalDate day, List<NoticeWindow> out) {
        LocalTime at = parseTime(e.timeHm);
        LocalDateTime dayFire = null;
        LocalDateTime dayExpires = null;
        if (e.remindSameDay) {
            if (at == null) {
                dayFire = LocalDateTime.of(day, ALL_DAY_FIRE);
                dayExpires = LocalDateTime.of(day, ALL_DAY_EXPIRES);
            } else {
                LocalDateTime eventAt = LocalDateTime.of(day, at);
                dayFire = eventAt.minusMinutes(e.leadMinutes);
                if (isNight(at)) {
                    // Cita nocturna (un taxi a las 05:00): avisa de noche,
                    // como mucho 1 h antes (§7).
                    LocalDateTime earliest = eventAt.minusMinutes(60);
                    if (dayFire.isBefore(earliest)) dayFire = earliest;
                } else if (isNight(dayFire.toLocalTime())) {
                    // Aviso diurno que caería de noche: sale a las 07:00, o
                    // 5 min antes de la cita si eso es antes (§7).
                    LocalDateTime morning = LocalDateTime.of(day, NIGHT_END);
                    LocalDateTime fiveBefore = eventAt.minusMinutes(5);
                    dayFire = fiveBefore.isBefore(morning) ? fiveBefore : morning;
                }
                dayExpires = eventAt.plusHours(1);
            }
        }
        if (e.remindDayBefore) {
            LocalDate eve = day.minusDays(1);
            LocalDateTime eveFire = LocalDateTime.of(eve, EVE_FIRE);
            LocalDateTime eveExpires = LocalDateTime.of(eve, EVE_EXPIRES);
            if (dayFire != null && dayFire.isBefore(eveExpires)) eveExpires = dayFire;
            if (eveExpires.isAfter(eveFire)) {
                out.add(new NoticeWindow(e, day, NoticeKind.EVE, eveFire, eveExpires));
            }
        }
        if (dayFire != null) {
            out.add(new NoticeWindow(e, day, NoticeKind.DAY, dayFire, dayExpires));
        }
    }

    /** Avisos en curso ahora, el que antes caduca primero; una tarjeta por cita y día. */
    static List<NoticeWindow> dueWindows(List<Event> events, LocalDateTime now) {
        List<NoticeWindow> out = new ArrayList<>();
        for (Event e : events) {
            for (NoticeWindow w : windows(e, now.toLocalDate())) {
                if (w.isDue(now)) out.add(w);
            }
        }
        out.sort(Comparator.comparing((NoticeWindow w) -> w.expiresAt)
                .thenComparing(w -> w.kind == NoticeKind.DAY ? 0 : 1));
        List<NoticeWindow> deduped = new ArrayList<>();
        for (NoticeWindow w : out) {
            boolean seen = false;
            for (NoticeWindow kept : deduped) {
                if (kept.ackKey().equals(w.ackKey())) { seen = true; break; }
            }
            if (!seen) deduped.add(w);
        }
        return deduped;
    }

    /** Próxima hora a la que sale un aviso (única alarma exacta, §6.1). */
    static LocalDateTime nextFireAfter(List<Event> events, LocalDateTime now) {
        LocalDateTime best = null;
        for (Event e : events) {
            for (NoticeWindow w : windows(e, now.toLocalDate())) {
                if (w.fireAt.isAfter(now) && (best == null || w.fireAt.isBefore(best))) {
                    best = w.fireAt;
                }
            }
        }
        return best;
    }

    /** Citas de hoy y mañana para la tarjeta bajo el reloj (§8). */
    static List<NoticeWindow> upcomingTodayTomorrow(List<Event> events, LocalDateTime now) {
        List<NoticeWindow> out = new ArrayList<>();
        for (Event e : events) {
            LocalDate next = occurrenceOnOrAfter(e, now.toLocalDate());
            if (next == null || next.isAfter(now.toLocalDate().plusDays(1))) continue;
            LocalTime at = parseTime(e.timeHm);
            if (at != null && next.equals(now.toLocalDate())
                    && LocalDateTime.of(next, at).plusHours(1).isBefore(now)) {
                continue;
            }
            List<NoticeWindow> ws = new ArrayList<>();
            addWindowsFor(e, next, ws);
            if (ws.isEmpty()) {
                // Sin avisos también sale en su agenda (§8).
                ws.add(new NoticeWindow(e, next, NoticeKind.DAY,
                        LocalDateTime.of(next, LocalTime.MIDNIGHT),
                        LocalDateTime.of(next.plusDays(1), LocalTime.MIDNIGHT)));
            }
            NoticeWindow pick = ws.get(0);
            for (NoticeWindow w : ws) {
                if (w.isDue(now)) { pick = w; break; }
                if (w.kind == NoticeKind.DAY) pick = w;
            }
            out.add(pick);
        }
        out.sort(Comparator.comparing((NoticeWindow w) -> w.occurrence)
                .thenComparing(w -> w.event.timeHm == null ? "" : w.event.timeHm)
                .thenComparing(w -> w.event.title.toLowerCase(Locale.ROOT)));
        return out;
    }

    // ---- Voz (§7, §8) ----

    /**
     * ¿Puede decirse este aviso ahora? De noche solo el de una cita
     * nocturna; silencio o timbre no normal = pantalla sin sonido;
     * ocupada espera y esa espera no cuenta como intento.
     */
    static boolean voiceAllowed(NoticeWindow w, LocalDateTime now,
                                boolean busy, boolean quiet, boolean ringerNormal) {
        if (busy || quiet || !ringerNormal) return false;
        if (isNight(now.toLocalTime())) {
            LocalTime at = parseTime(w.event.timeHm);
            return at != null && isNight(at) && w.kind == NoticeKind.DAY;
        }
        return true;
    }

    /** Reintento sin respuesta: +10 y +30, máximo 3; nunca de noche ni caducada (§7). */
    static boolean retryDue(LocalDateTime firstSpokenAt, int attempts, LocalDateTime now,
                            NoticeWindow w, boolean confirmed, boolean seen) {
        if (confirmed || seen || firstSpokenAt == null) return false;
        if (attempts <= 0 || attempts >= MAX_SPOKEN_ATTEMPTS) return false;
        if (isNight(now.toLocalTime())) return false;
        if (!now.isBefore(w.expiresAt)) return false;
        LocalTime at = parseTime(w.event.timeHm);
        if (at != null && !now.isBefore(LocalDateTime.of(w.occurrence, at))) return false;
        return !now.isBefore(firstSpokenAt.plusMinutes(RETRY_AFTER_MIN[attempts - 1]));
    }

    /** «MAÑANA 10:00» / «HOY 10:00» / «ESTA NOCHE 00:30» / «HOY» (§8). */
    static String cardWhenLabel(NoticeWindow w, LocalDate today) {
        LocalTime at = parseTime(w.event.timeHm);
        String day;
        if (w.occurrence.equals(today)) {
            day = at != null && (!at.isBefore(NIGHT_START) || at.isBefore(NIGHT_END)) ? "ESTA NOCHE" : "HOY";
        } else if (w.occurrence.equals(today.plusDays(1))) {
            day = at != null && at.isBefore(NIGHT_END) ? "ESTA NOCHE" : "MAÑANA";
        } else {
            day = w.occurrence.toString();
        }
        return at == null ? day : day + " " + w.event.timeHm;
    }

    /** Una sola frase para todos los avisos que tocan, como mucho 3 (§7). */
    static String speechPhrase(List<NoticeWindow> due, LocalDate today) {
        if (due == null || due.isEmpty()) return "";
        StringBuilder sb = new StringBuilder();
        int n = Math.min(3, due.size());
        for (int i = 0; i < n; i++) {
            NoticeWindow w = due.get(i);
            if (i > 0) sb.append(" También: ");
            sb.append(spokenWhen(w, today)).append(" tienes ")
                    .append(spokenText(w.event.title.trim()));
            if (!w.event.place.trim().isEmpty()) {
                sb.append(", en ").append(spokenText(w.event.place.trim()));
            }
            sb.append(".");
        }
        if (due.size() > n) sb.append(" Y tienes más cosas en tu agenda.");
        sb.append(" ¿Lo has entendido?");
        return sb.toString();
    }

    private static String spokenWhen(NoticeWindow w, LocalDate today) {
        LocalTime at = parseTime(w.event.timeHm);
        String day;
        if (w.occurrence.equals(today)) {
            day = at != null && (!at.isBefore(NIGHT_START) || at.isBefore(NIGHT_END)) ? "Esta noche" : "Hoy";
        } else if (w.occurrence.equals(today.plusDays(1))) {
            day = at != null && at.isBefore(NIGHT_END) ? "Esta noche" : "Mañana";
        } else {
            day = "El " + w.occurrence.getDayOfMonth();
        }
        return at == null ? day : day + " a las " + w.event.timeHm;
    }

    /** Cifras largas con pausas: nunca como un número de teléfono (§7). */
    static String spokenText(String s) {
        StringBuilder out = new StringBuilder();
        int i = 0;
        while (i < s.length()) {
            char c = s.charAt(i);
            if (c >= '0' && c <= '9') {
                int j = i;
                while (j < s.length() && s.charAt(j) >= '0' && s.charAt(j) <= '9') j++;
                String digits = s.substring(i, j);
                if (digits.length() >= 4) {
                    for (int k = 0; k < digits.length(); k++) {
                        if (k > 0) out.append(", ");
                        out.append(digits.charAt(k));
                    }
                } else {
                    out.append(digits);
                }
                i = j;
            } else {
                out.append(c);
                i++;
            }
        }
        return out.toString();
    }

    /** Solo confirma un «sí» del conjunto cerrado; nunca por descarte (§7). */
    static boolean confirmationFromSpeech(String heard) {
        if (heard == null) return false;
        String s = Normalizer.normalize(heard.toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}", "")
                .replaceAll("[^a-zñ ]", " ")
                .replaceAll("\\s+", " ")
                .trim();
        switch (s) {
            case "si":
            case "vale":
            case "entendido":
            case "de acuerdo":
            case "si entendido":
            case "vale entendido":
            case "si vale":
                return true;
            default:
                return false;
        }
    }
}
