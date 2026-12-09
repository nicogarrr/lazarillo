package org.lazarillo.os;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Bus EMTUSA (mejora F): lógica pura y testable de la tarjeta de bus del kiosk.
 *
 * El móvil NO habla con EMTUSA: llama a la Edge Function emtusa-bus de Supabase
 * (las credenciales viven en secrets del servidor) y esta clase interpreta su
 * respuesta. Reglas honestas del diseño:
 *   - Si la función responde simulado:true (aún no hay cuenta EMTUSA), la UI lo
 *     etiqueta como SIMULADO; los minutos falsos nunca se hacen pasar por reales.
 *   - Si no hay conexión, la UI muestra la hora del último dato bueno, nunca
 *     minutos viejos como si fueran de ahora.
 * Sin Android: se ensaya en JVM con BusCoreTest.
 */
final class BusCore {
    private BusCore() {}

    /** Una llegada: línea, destino y minutos (-1 = la API no dio minutos). */
    static final class BusArrivalRow {
        final String linea;
        final String destino;
        final int minutos;
        final String actualizado; // "15:56:06" o ""

        BusArrivalRow(String linea, String destino, int minutos, String actualizado) {
            this.linea = linea;
            this.destino = destino;
            this.minutos = minutos;
            this.actualizado = actualizado;
        }
    }

    /** Las llegadas de una parada configurada por la familia. */
    static final class BusStopArrivals {
        final int idparada;
        final String descripcion;
        final List<BusArrivalRow> llegadas;
        /** true = la función no pudo leer ESTA parada ("no sé"), distinto de "sin buses". */
        final boolean sinDatos;

        BusStopArrivals(int idparada, String descripcion, List<BusArrivalRow> llegadas,
                        boolean sinDatos) {
            this.idparada = idparada;
            this.descripcion = descripcion;
            this.llegadas = llegadas;
            this.sinDatos = sinDatos;
        }
    }

    /** La respuesta completa de la función + cuándo se recibió. */
    static final class BusSnapshot {
        final List<BusStopArrivals> paradas;
        final boolean simulado;
        final long fetchedAtMs;

        BusSnapshot(List<BusStopArrivals> paradas, boolean simulado, long fetchedAtMs) {
            this.paradas = paradas;
            this.simulado = simulado;
            this.fetchedAtMs = fetchedAtMs;
        }

        /** Ninguna parada tiene buses Y todas se leyeron bien: "no hay buses" de verdad. */
        boolean vacio() {
            if (paradas.isEmpty()) return false; // lista vacía = "no sé", no "no hay buses"
            for (BusStopArrivals p : paradas) {
                if (p.sinDatos || !p.llegadas.isEmpty()) return false;
            }
            return true;
        }
    }

    /**
     * La función contestó pero sin ninguna parada (RLS que oculta las filas, elder_id que no
     * casa, o la familia aún no guardó paradas): no sabemos, así que no se afirma "no hay buses".
     */
    static boolean sinParadas(BusSnapshot s) {
        return s != null && s.paradas.isEmpty();
    }

    /** Todas las paradas llegaron como "sin datos": la hora de actualización no significa nada. */
    static boolean todasSinDatos(BusSnapshot s) {
        if (s == null || s.paradas.isEmpty()) return false;
        for (BusStopArrivals p : s.paradas) {
            if (!p.sinDatos) return false;
        }
        return true;
    }

    /** Tope de edad de los minutos que se enseñan sin red: pasado esto, ya no valen. */
    static final long MAX_EDAD_MINUTOS = 10;

    /** true si los datos son demasiado viejos para enseñar minutos sin conexión. */
    static boolean caducado(BusSnapshot s, long nowMs) {
        return s == null || edadMinutos(s, nowMs) > MAX_EDAD_MINUTOS;
    }

    /** Interpreta el JSON de la función emtusa-bus; lanza JSONException si no es su forma. */
    static BusSnapshot parse(String json, long nowMs) throws JSONException {
        JSONObject root = new JSONObject(json);
        boolean simulado = root.optBoolean("simulado", false);
        JSONArray arr = root.optJSONArray("paradas");
        List<BusStopArrivals> paradas = new ArrayList<>();
        if (arr != null) {
            for (int i = 0; i < arr.length(); i++) {
                JSONObject p = arr.getJSONObject(i);
                boolean sinDatos = p.has("error") || !p.has("llegadas");
                JSONArray l = p.optJSONArray("llegadas");
                List<BusArrivalRow> llegadas = new ArrayList<>();
                if (l != null) {
                    for (int j = 0; j < l.length(); j++) {
                        JSONObject o = l.getJSONObject(j);
                        llegadas.add(new BusArrivalRow(
                                o.optString("linea", "?"),
                                o.optString("destino", "").trim(),
                                o.isNull("minutos") ? -1 : o.optInt("minutos", -1),
                                o.isNull("actualizado") ? "" : o.optString("actualizado", "")));
                    }
                }
                paradas.add(new BusStopArrivals(
                        p.optInt("idparada", 0),
                        p.optString("descripcion", "Parada").trim(),
                        llegadas, sinDatos));
            }
        }
        return new BusSnapshot(paradas, simulado, nowMs);
    }

    /** "4 MIN", "1 MIN", "AHORA" si está llegando; "--" si la API no dio minutos. */
    static String formatMinutos(int minutos) {
        if (minutos < 0) return "--";
        if (minutos == 0) return "AHORA";
        return minutos + " MIN";
    }

    /** "6 → PORCEYO": la línea tal y como la da EMTUSA (sin inventar prefijos). */
    static String tituloFila(BusArrivalRow r) {
        if (r.destino.isEmpty()) return r.linea;
        return r.linea + " → " + r.destino;
    }

    /** Edad del dato para el aviso de "sin conexión": minutos desde la última buena. */
    static long edadMinutos(BusSnapshot s, long nowMs) {
        if (s == null || s.fetchedAtMs <= 0 || nowMs < s.fetchedAtMs) return 0;
        return (nowMs - s.fetchedAtMs) / 60_000L;
    }
}
