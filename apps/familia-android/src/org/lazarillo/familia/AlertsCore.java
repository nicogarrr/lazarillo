package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Avisos del AlertEngine del móvil del mayor (elder_alert_messages, 006):
 * parseo y ordenación puros, sin red ni Android, testables en JVM. La
 * pantalla "Avisos" los pinta tal cual: el texto YA trae la marca
 * [Lazarillo SIMULADO] mientras el canal real no esté autorizado, y los
 * destinatarios son etiquetas simbólicas (nunca teléfonos).
 */
public final class AlertsCore {
    private AlertsCore() {}

    /** Tope de avisos recordados: los más recientes primero (la consulta ya viene desc). */
    public static final int MAX_KNOWN_KEYS = 200;

    /** Línea base de avisos conocidos, persistida para sobrevivir al proceso. */
    public static final class Baseline {
        public final boolean loaded;
        public final List<String> keysRecentFirst;

        private Baseline(boolean loaded, List<String> keysRecentFirst) {
            this.loaded = loaded;
            this.keysRecentFirst = keysRecentFirst;
        }
    }

    /**
     * Serializa la línea base (JSON pequeño en SharedPreferences). Sin esto,
     * cada proceso nuevo solo "aprende" la lista y no notifica nada: con el
     * sondeo con la app cerrada (AlertsPollReceiver) un SOS no llegaría NUNCA.
     */
    public static String encodeBaseline(List<String> keysRecentFirst, boolean loaded) {
        JSONObject o = new JSONObject();
        JSONArray arr = new JSONArray();
        if (keysRecentFirst != null) {
            int n = Math.min(keysRecentFirst.size(), MAX_KNOWN_KEYS);
            for (int i = 0; i < n; i++) {
                String k = keysRecentFirst.get(i);
                if (k != null && !k.isEmpty()) arr.put(k);
            }
        }
        try {
            o.put("loaded", loaded);
            o.put("keys", arr);
        } catch (JSONException ignored) {
            // claves y booleano nunca fallan
        }
        return o.toString();
    }

    /** Lo guardado; cualquier cosa rota es línea base vacía sin cargar (no notifica de más). */
    public static Baseline decodeBaseline(String raw) {
        if (raw == null || raw.isEmpty()) return new Baseline(false, new ArrayList<>());
        try {
            JSONObject o = new JSONObject(raw);
            JSONArray arr = o.optJSONArray("keys");
            List<String> keys = new ArrayList<>();
            if (arr != null) {
                for (int i = 0; i < arr.length() && keys.size() < MAX_KNOWN_KEYS; i++) {
                    String k = arr.optString(i, "");
                    if (!k.isEmpty()) keys.add(k);
                }
            }
            return new Baseline(o.optBoolean("loaded", false), keys);
        } catch (JSONException e) {
            return new Baseline(false, new ArrayList<>());
        }
    }

    /** Nivel de severidad para el distintivo: 0 INFO … 3 CRITICO. */
    public static int nivelRank(String nivel) {
        if ("CRITICO".equals(nivel)) return 3;
        if ("AVISO".equals(nivel)) return 2;
        if ("VIGILANCIA".equals(nivel)) return 1;
        return 0; // INFO y cualquier valor desconocido: lo más suave
    }

    public static final class AlertMsg {
        public final String elderId;
        public final String alertaId;
        public final String nivel;
        public final String accion;
        public final String texto;
        public final String occurredAt;
        /** id bigint de elder_alert_messages; 0 si el servidor no lo manda. */
        public final long messageId;
        public final String acknowledgedAt;
        public final String acknowledgedBy;
        public final String resolvedAt;
        public final String resolvedBy;

        AlertMsg(String elderId, String alertaId, String nivel, String accion,
                 String texto, String occurredAt, long messageId,
                 String acknowledgedAt, String acknowledgedBy,
                 String resolvedAt, String resolvedBy) {
            this.elderId = elderId == null ? "" : elderId;
            this.alertaId = alertaId == null ? "" : alertaId;
            this.nivel = nivel == null ? "INFO" : nivel;
            this.accion = accion == null ? "" : accion;
            this.texto = texto == null ? "" : texto;
            this.occurredAt = occurredAt == null ? "" : occurredAt;
            this.messageId = messageId;
            this.acknowledgedAt = acknowledgedAt == null ? "" : acknowledgedAt;
            this.acknowledgedBy = acknowledgedBy == null ? "" : acknowledgedBy;
            this.resolvedAt = resolvedAt == null ? "" : resolvedAt;
            this.resolvedBy = resolvedBy == null ? "" : resolvedBy;
        }

        public boolean acknowledged() {
            return !acknowledgedAt.isEmpty();
        }

        public boolean resolved() {
            return !resolvedAt.isEmpty();
        }

        /** Se puede pulsar «Me encargo»: hay id de mensaje y nadie lo ha cogido aún. */
        public boolean pendingAck() {
            return messageId > 0 && !acknowledged() && !resolved();
        }
    }

    /**
     * Filas de PostgREST (ya ordenadas por occurred_at desc en la consulta).
     * Filas malformadas se saltan: un aviso roto no tumba la lista.
     */
    public static List<AlertMsg> parse(JSONArray rows) {
        List<AlertMsg> out = new ArrayList<>();
        if (rows == null) return out;
        for (int i = 0; i < rows.length(); i++) {
            JSONObject o = rows.optJSONObject(i);
            if (o == null) continue;
            String texto = o.optString("texto", "");
            if (texto.isEmpty()) continue; // un aviso sin texto no dice nada
            out.add(new AlertMsg(
                    o.optString("elder_id", ""),
                    o.optString("alerta_id", ""),
                    o.optString("nivel", "INFO"),
                    o.optString("accion", ""),
                    texto,
                    o.optString("occurred_at", ""),
                    o.optLong("id", 0),
                    textoNoNulo(o, "acknowledged_at"),
                    textoNoNulo(o, "acknowledged_by"),
                    textoNoNulo(o, "resolved_at"),
                    textoNoNulo(o, "resolved_by")));
        }
        return out;
    }

    /** Columna de texto opcional: JSON null y ausente valen "". */
    private static String textoNoNulo(JSONObject o, String key) {
        return o.has(key) && !o.isNull(key) ? o.optString(key, "") : "";
    }

    /** Cuerpo de rpc/lazarillo_ack_alert: p_message_id y p_resolve. */
    public static String ackBody(long messageId, boolean resolve) {
        JSONObject o = new JSONObject();
        try {
            o.put("p_message_id", messageId);
            o.put("p_resolve", resolve);
        } catch (JSONException ignored) {
            // números y booleanos nunca fallan
        }
        return o.toString();
    }

    /** Cuerpo de rpc/lazarillo_confirm_alert (migración 022): voy/llamo/no_puedo/resuelto. */
    public static String confirmBody(long messageId, String kind) {
        JSONObject o = new JSONObject();
        try {
            o.put("p_message_id", messageId);
            o.put("p_kind", kind == null ? "" : kind);
        } catch (JSONException ignored) {
            // números y textos nunca fallan
        }
        return o.toString();
    }

    /**
     * «Atendido por ti», «Atendido por un familiar» o «Resuelto», con la fecha
     * local tras un punto medio si se entiende; "" si sigue pendiente.
     */
    public static String estadoTexto(AlertMsg m, String currentUserId) {
        return estadoTexto(m, currentUserId, TimeZone.getDefault());
    }

    /** Igual que estadoTexto(AlertMsg, String) pero con zona explícita (tests). */
    public static String estadoTexto(AlertMsg m, String currentUserId, TimeZone tz) {
        if (m == null) return "";
        if (m.resolved()) return conFecha("Resuelto", m.resolvedAt, tz);
        if (m.acknowledged()) {
            boolean mine = currentUserId != null && !currentUserId.isEmpty()
                    && currentUserId.equals(m.acknowledgedBy);
            return conFecha(mine ? "Atendido por ti" : "Atendido por un familiar",
                    m.acknowledgedAt, tz);
        }
        return "";
    }

    private static String conFecha(String label, String iso, TimeZone tz) {
        String fecha = fechaCorta(iso, tz);
        return fecha.isEmpty() ? label : label + " · " + fecha;
    }

    /** occurred_at (timestamptz, suele venir en UTC) → hora LOCAL del
     *  dispositivo de la familia: "9 dic 13:30". Mostrar la hora UTC tal
     *  cual daría un desfase de 1-2 h en avisos de seguridad (auditoría
     *  9 dic). Si el texto no se entiende, "" (mejor vacío que una hora
     *  ambigua). */
    public static String fechaCorta(String iso) {
        return fechaCorta(iso, TimeZone.getDefault());
    }

    /** Igual que fechaCorta(String) pero con zona explícita (tests). */
    public static String fechaCorta(String iso, TimeZone tz) {
        if (iso == null || iso.length() < 19) return "";
        Date when;
        try {
            SimpleDateFormat in = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US);
            in.setLenient(false);
            // Postgres puede traer fracción de segundo: la cortamos antes del offset.
            String limpio = recortaFraccion(iso);
            when = in.parse(limpio);
        } catch (java.text.ParseException e) {
            return "";
        }
        if (when == null) return "";
        // Meses propios, no SimpleDateFormat("MMM"): con CLDR (JDK 9+) es-ES
        // da "dic." con punto y con JCL no; el texto debe ser estable en
        // cualquier JDK/dispositivo (auditoría 9 dic, lector v3).
        java.util.Calendar cal = java.util.Calendar.getInstance(tz, Locale.US);
        cal.setTime(when);
        String[] meses = {"ene", "feb", "mar", "abr", "may", "jun",
                "jul", "ago", "sep", "oct", "nov", "dic"};
        return cal.get(java.util.Calendar.DAY_OF_MONTH) + " "
                + meses[cal.get(java.util.Calendar.MONTH)] + " "
                + String.format(Locale.US, "%02d:%02d",
                        cal.get(java.util.Calendar.HOUR_OF_DAY),
                        cal.get(java.util.Calendar.MINUTE));
    }

    /** "…T12:30:00.123456+00:00" → "…T12:30:00+00:00" (XXX = offset ISO con colon). */
    private static String recortaFraccion(String iso) {
        int dot = iso.indexOf('.');
        if (dot < 0) return iso;
        int off = Math.max(iso.lastIndexOf('+'), iso.lastIndexOf('-', iso.indexOf('T')));
        if (off <= dot) return iso.substring(0, dot);
        return iso.substring(0, dot) + iso.substring(off);
    }
}
