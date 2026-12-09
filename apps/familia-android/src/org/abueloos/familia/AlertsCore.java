package org.abueloos.familia;

import org.json.JSONArray;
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

        AlertMsg(String elderId, String alertaId, String nivel, String accion,
                 String texto, String occurredAt) {
            this.elderId = elderId == null ? "" : elderId;
            this.alertaId = alertaId == null ? "" : alertaId;
            this.nivel = nivel == null ? "INFO" : nivel;
            this.accion = accion == null ? "" : accion;
            this.texto = texto == null ? "" : texto;
            this.occurredAt = occurredAt == null ? "" : occurredAt;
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
                    o.optString("occurred_at", "")));
        }
        return out;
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
