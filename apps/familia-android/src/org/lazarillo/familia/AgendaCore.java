/*
 * Adaptado de AbueloOS (htsecurity/movil-abuelos) v0.3.0, commit 0f4425b,
 * bajo licencia MIT. Copyright (c) 2026 AbueloOS contributors.
 * Ver NOTICE y LICENSES/AbueloOS-MIT.txt. Adaptado a LazarilloOs: sin firma
 * HMAC ni clave anon; autorización por Supabase Auth + RLS (migración 023)
 * y contrato docs/AGENDA.md, que manda si algo no cuadra.
 */
package org.lazarillo.familia;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Núcleo puro de la pestaña Agenda (familia Android): modelo de una cita,
 * regla de texto de docs/AGENDA.md §5 (la misma que aplica la base en la
 * 023: título 1-40, lugar 0-40, sin enlaces ni teléfonos), id atado al
 * mayor (§3), versión monótona, cuerpos de escritura y estado que se le
 * enseña a la familia a partir de acks/refusals. Sin tipos Android: se
 * prueba en la JVM (AgendaCoreTest). Quien pinta es AgendaScreen y quien
 * habla con la nube, FamilyStore.
 */
final class AgendaCore {
    private AgendaCore() {}

    static final int MAX_TITLE_CHARS = 40;
    static final int MAX_PLACE_CHARS = 40;
    static final int[] LEAD_CHOICES = {15, 30, 60, 120, 180};
    static final String[] REPEATS = {"none", "weekly", "yearly"};
    static final String[] REPEAT_LABELS = {"Una vez", "Cada semana", "Cada año"};

    /** Una cita activa tal como la devuelve elder_events (023). */
    static final class Event {
        String id = "";
        String elderId = "";
        String title = "";
        String place = "";
        /** Fecha de pared ISO (yyyy-MM-dd), sin zona. */
        String dateIso = "";
        /** Hora de pared HH:MM, o null = todo el día. */
        String timeHm;
        String repeat = "none";
        boolean remindDayBefore = true;
        boolean remindSameDay = true;
        int leadMinutes = 60;
        long versionAt;
        /** updated_at leído de la nube: condición del PATCH (docs/AGENDA.md §4). */
        String updatedAt = "";

        Event copy() {
            Event e = new Event();
            e.id = id; e.elderId = elderId; e.title = title; e.place = place;
            e.dateIso = dateIso; e.timeHm = timeHm; e.repeat = repeat;
            e.remindDayBefore = remindDayBefore; e.remindSameDay = remindSameDay;
            e.leadMinutes = leadMinutes; e.versionAt = versionAt; e.updatedAt = updatedAt;
            return e;
        }
    }

    /** Lo que hizo su móvil un día de la cita (elder_event_acks, solo lectura aquí). */
    static final class Ack {
        String eventId = "";
        String elderId = "";
        String occurrenceDate = "";
        String dayBeforeAt = "";
        String sameDayAt = "";
        String spokenAt = "";
        String seenAt = "";
        String confirmedAt = "";
        String confirmMethod = "";
    }

    /** Una cita que su móvil no quiso enseñar (elder_event_refusals). */
    static final class Refusal {
        String eventId = "";
        String elderId = "";
        long versionAt;
        String reason = "";
    }

    // ------------------------------------------------------------------------------------------
    // Identidad y versión (docs/AGENDA.md §3)

    /**
     * Id atado a su mayor: los 16 primeros hex de sha256(elder + "/" + últimos
     * 17 caracteres del uuid semilla) sustituyen el principio del uuid. Atar
     * dos veces da lo mismo. La 023 lo exige en cada escritura.
     */
    static String bindId(String elderId, String seedUuid) {
        String seed = seedUuid == null ? "" : seedUuid.trim().toLowerCase(Locale.ROOT);
        if (seed.length() != 36) throw new IllegalArgumentException("uuid no válido");
        String rest = seed.substring(19); // 17 últimos caracteres
        String h = sha256Hex((elderId == null ? "" : elderId) + "/" + rest);
        return h.substring(0, 8) + "-" + h.substring(8, 12) + "-" + h.substring(12, 16)
                + seed.substring(18);
    }

    /** Id nuevo para una cita de este mayor (uuid aleatorio atado). */
    static String newId(String elderId) {
        return bindId(elderId, UUID.randomUUID().toString());
    }

    /** ¿Este id está atado a este mayor? (lo que comprueba el CHECK de la 023). */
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

    /** Versión de un cambio: ahora, y siempre estrictamente mayor que la anterior. */
    static long nextVersion(long nowMs, long previousVersionAt) {
        return Math.max(nowMs, previousVersionAt + 1);
    }

    // ------------------------------------------------------------------------------------------
    // Regla de texto (docs/AGENDA.md §5)

    // Enlace pegado al punto (o con espacios antes): no pasa nunca. Con
    // espacios tras el punto solo cuentan los finales fuertes al final del
    // texto, para que «Médico. Es a las 10» y «Sr. De la Fuente» pasen (§5).
    private static final String TLD = "(com|net|org|es|info|xyz|top|ly|me|io|eu|gd|co|cc|tk|ws"
            + "|biz|pro|click|link|online|site|app|shop|store|live|vip|bank|cat|gal|eus|fr"
            + "|pt|uk|de|it|ru|cn|us|tv|to|be|ch|nl|ml|ga|cf|gq|buzz|icu|fun|club|bit|lat"
            + "|mx|ar|cl|support|help|page|web|tech|center|services|secure|pay|cash|email"
            + "|mobi|digital|cloud|news|today|space|website)";
    private static final Pattern LINK = Pattern.compile(
            "(?i)([a-z]{2,10}://|www\\s*\\.|[a-z0-9-]\\.[a-z]{2,}/"
                    + "|[a-z0-9-]\\s*\\." + TLD + "(?![a-z0-9])"
                    + "|[a-z0-9-]\\s*\\.\\s{1,2}" + TLD + "(?![a-z0-9\\s]))");
    // Una fecha u hora con cifras a 3 caracteres o menos por delante no se
    // quita: «612.12.11.78» sigue contando como teléfono (§5).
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
        // trim: sin el, el espacio de union deja «caixabank. com » sin final
        // de texto y el enlace con espacios tras el punto se colaba.
        String all = normalize(t + " " + p).trim();
        if (LINK.matcher(all).find()) return "La agenda no admite enlaces.";
        if (hasPhone(all)) return "La agenda no admite números de teléfono.";
        return null;
    }

    private static int codePoints(String s) {
        return s.codePointCount(0, s.length());
    }

    /** Puntos de ancho completo e ideográfico cuentan como punto; NBSP como espacio (§5). */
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
            // Dígitos que no son 0-9 (ancho completo, arábigo-índicos, en círculo, volados...).
            if (Character.isDigit(cp) && (cp < '0' || cp > '9')) return true;
            if (cp == 0x00B2 || cp == 0x00B3 || cp == 0x00B9) return true;
            if (cp >= 0x2460 && cp <= 0x24FF) return true;
            if (cp >= 0x1D7CE && cp <= 0x1D7FF) return true;
        }
        return false;
    }

    /**
     * Teléfono: 9 o más cifras unidas por cualquier cosa que no sea una letra,
     * una vez quitadas las fechas y luego las horas (§5). Título y lugar juntos:
     * un número partido entre los dos también cuenta.
     */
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
            // Cualquier otro separador (espacio, guión, barra, paréntesis) no corta el número.
        }
        return false;
    }

    // ------------------------------------------------------------------------------------------
    // Fechas: próxima vez que toca

    /** Fecha ISO de la próxima vez que toca (hoy incluido), o null si ya pasó y no se repite. */
    static String nextOccurrenceIso(Event e, String todayIso) {
        LocalDate start = parseDate(e.dateIso);
        LocalDate today = parseDate(todayIso);
        if (start == null || today == null) return null;
        if (!start.isBefore(today)) return e.dateIso;
        if ("weekly".equals(e.repeat)) {
            long days = today.toEpochDay() - start.toEpochDay();
            long add = ((days + 6) / 7) * 7;
            return start.plusDays(add).toString();
        }
        if ("yearly".equals(e.repeat)) {
            LocalDate candidate = yearlyOn(start, today.getYear());
            if (candidate.isBefore(today)) candidate = yearlyOn(start, today.getYear() + 1);
            return candidate.toString();
        }
        return null;
    }

    /** Un 29 de febrero cae el 28 en los años sin él (§3). */
    private static LocalDate yearlyOn(LocalDate start, int year) {
        int day = Math.min(start.getDayOfMonth(),
                LocalDate.of(year, start.getMonthValue(), 1).lengthOfMonth());
        return LocalDate.of(year, start.getMonthValue(), day);
    }

    static LocalDate parseDate(String iso) {
        if (iso == null) return null;
        try {
            return LocalDate.parse(iso.trim());
        } catch (Exception ex) {
            return null;
        }
    }

    /** «Hoy · 10:00», «Mañana», «sábado 20 dic · 10:00» (sin hora = todo el día). */
    static String whenLabel(Event e, String todayIso) {
        String next = nextOccurrenceIso(e, todayIso);
        String date = next != null ? next : e.dateIso;
        LocalDate d = parseDate(date);
        LocalDate today = parseDate(todayIso);
        String day;
        if (d == null) {
            day = date;
        } else if (today != null && d.equals(today)) {
            day = "Hoy";
        } else if (today != null && d.equals(today.plusDays(1))) {
            day = "Mañana";
        } else {
            day = d.format(DateTimeFormatter.ofPattern("EEEE d MMM", new Locale("es", "ES")));
        }
        String time = e.timeHm == null || e.timeHm.isEmpty() ? "" : " · " + e.timeHm;
        String repeat = "weekly".equals(e.repeat) ? " · cada semana"
                : "yearly".equals(e.repeat) ? " · cada año" : "";
        String past = next == null ? " · ya pasó" : "";
        return day + time + repeat + past;
    }

    /** Próximas primero (por próxima vez y hora); las ya pasadas, al final. */
    static List<Event> sortedForFamily(List<Event> events, String todayIso) {
        List<Event> out = new ArrayList<>(events);
        out.sort(Comparator
                .comparing((Event e) -> {
                    String next = nextOccurrenceIso(e, todayIso);
                    return next == null ? "9999-12-31" : next;
                })
                .thenComparing(e -> e.timeHm == null ? "" : e.timeHm)
                .thenComparing(e -> e.title.toLowerCase(Locale.ROOT)));
        return out;
    }

    // ------------------------------------------------------------------------------------------
    // Estado para la familia (acks y refusals, docs/AGENDA.md §4)

    /**
     * Una línea honesta: confirmado solo si su móvil lo confirmó (nunca se
     * infiere de que sonó o se abrió); refusal solo si es de esta versión.
     */
    static String statusLabel(Event e, Ack ack, Refusal refusal, String todayIso) {
        if (refusal != null && refusal.versionAt != 0 && refusal.versionAt == e.versionAt) {
            switch (refusal.reason) {
                case "invalid":
                    return "Su móvil no pudo leerla. Vuelve a guardarla.";
                case "older":
                    return "Su móvil ya vio una versión más nueva y no aceptó esta. "
                            + "Si esta es la buena, vuelve a guardarla; si no, bórrala.";
                case "deleted":
                    return "Su móvil no la aceptó porque ya la tenía borrada. "
                            + "Bórrala de aquí, o guárdala otra vez si quieres que se la recuerde.";
                case "deletion":
                    return "Su móvil no aceptó el borrado.";
                default:
                    return "Su móvil no aceptó esta cita. Vuelve a guardarla.";
            }
        }
        if (ack != null && !ack.confirmedAt.isEmpty()) {
            String how = "voice".equals(ack.confirmMethod) ? "por voz" : "tocando";
            String at = hhmmOf(ack.confirmedAt);
            return "Confirmado que lo ha entendido (" + how + (at.isEmpty() ? "" : ", " + at) + ").";
        }
        if (ack != null && !ack.seenAt.isEmpty()) return "Abrió la tarjeta, pero aún no lo ha confirmado.";
        if (ack != null && !ack.spokenAt.isEmpty()) return "Se lo ha dicho en voz alta; aún sin confirmar.";
        if (ack != null && (!ack.sameDayAt.isEmpty() || !ack.dayBeforeAt.isEmpty())) {
            return "Su móvil ya le ha avisado; aún sin confirmar.";
        }
        String next = nextOccurrenceIso(e, todayIso);
        if (next == null) return "Ya pasó y no consta confirmación.";
        if (e.remindDayBefore && e.remindSameDay) return "Se le avisará la víspera y el mismo día.";
        if (e.remindDayBefore) return "Se le avisará la víspera.";
        if (e.remindSameDay) return "Se le avisará el mismo día.";
        return "Sin avisos: solo saldrá en su agenda.";
    }

    /** HH:MM de un timestamptz ISO tal como lo devuelve PostgREST, o "". */
    static String hhmmOf(String timestamp) {
        if (timestamp == null) return "";
        int t = timestamp.indexOf('T');
        if (t < 0 || timestamp.length() < t + 6) return "";
        String hm = timestamp.substring(t + 1, t + 6);
        return hm.matches("[0-9]{2}:[0-9]{2}") ? hm : "";
    }

    // ------------------------------------------------------------------------------------------
    // Escrituras (docs/AGENDA.md §4): cuerpos y rutas

    /**
     * Cuerpo completo de crear/cambiar: todas las columnas de §3 menos active
     * y las que pone la base. Falla cerrado si el texto o el id no valen: nada
     * de eso debe llegar a la nube para que lo rechace sin explicación.
     */
    static String eventPayload(Event e, long versionAt) {
        String problem = textProblem(e.title, e.place);
        if (problem != null) throw new IllegalArgumentException(problem);
        if (!idBoundTo(e.elderId, e.id)) throw new IllegalArgumentException("id no atado a su mayor");
        if (parseDate(e.dateIso) == null) throw new IllegalArgumentException("fecha no válida");
        if (e.timeHm != null && !e.timeHm.matches("([01][0-9]|2[0-3]):[0-5][0-9]")) {
            throw new IllegalArgumentException("hora no válida");
        }
        boolean repeatOk = false;
        for (String r : REPEATS) repeatOk |= r.equals(e.repeat);
        if (!repeatOk) throw new IllegalArgumentException("repetición no válida");
        boolean leadOk = false;
        for (int lead : LEAD_CHOICES) leadOk |= lead == e.leadMinutes;
        if (!leadOk) throw new IllegalArgumentException("antelación no válida");
        return "{"
                + "\"id\":\"" + escapeJson(e.id) + "\""
                + ",\"elder_id\":\"" + escapeJson(e.elderId) + "\""
                + ",\"title\":\"" + escapeJson(e.title.trim()) + "\""
                + ",\"place\":\"" + escapeJson(e.place == null ? "" : e.place.trim()) + "\""
                + ",\"event_date\":\"" + e.dateIso + "\""
                + ",\"event_time\":" + (e.timeHm == null ? "null" : "\"" + e.timeHm + "\"")
                + ",\"repeat\":\"" + e.repeat + "\""
                + ",\"remind_day_before\":" + e.remindDayBefore
                + ",\"remind_same_day\":" + e.remindSameDay
                + ",\"lead_minutes\":" + e.leadMinutes
                + ",\"version_at\":" + versionAt
                + "}";
    }

    /** Borrar = tombstone con versión nueva; el contenido lo conserva la base. */
    static String deletePayload(long versionAt) {
        return "{\"active\":false,\"version_at\":" + versionAt + "}";
    }

    static String createPath() {
        return "elder_events?on_conflict=id";
    }

    static final String CREATE_PREFER = "resolution=ignore-duplicates,return=representation";

    /** PATCH condicionado a la fila leída: cero filas = cambió antes en la nube. */
    static String patchPath(String eventId, String updatedAtRead, String encUpdatedAt) {
        String path = "elder_events?id=eq." + eventId;
        if (updatedAtRead != null && !updatedAtRead.isEmpty()) {
            path += "&updated_at=eq." + encUpdatedAt;
        }
        return path;
    }

    static String escapeJson(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(String.format(Locale.ROOT, "\\u%04x", (int) c));
                    else sb.append(c);
            }
        }
        return sb.toString();
    }

    /** HH:MM de un event_time de PostgREST («10:00:00»), o null si es todo el día. */
    static String timeHmFromRow(String eventTime) {
        if (eventTime == null || eventTime.isEmpty() || "null".equals(eventTime)) return null;
        String hm = eventTime.length() >= 5 ? eventTime.substring(0, 5) : eventTime;
        return hm.matches("([01][0-9]|2[0-3]):[0-5][0-9]") ? hm : null;
    }
}
