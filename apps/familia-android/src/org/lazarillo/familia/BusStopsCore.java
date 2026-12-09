package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Paradas de bus del mayor (mejora F): lógica pura de la pantalla «Paradas de
 * bus». La familia busca paradas por nombre (Edge Function emtusa-bus) y guarda
 * hasta 4 en elder_bus_stops (migración 012). Sin Android: se ensaya en JVM.
 */
final class BusStopsCore {
    private BusStopsCore() {}

    /** Máximo por mayor; la migración 012 lo impone también en el servidor. */
    static final int MAX = 4;

    static final class Stop {
        final int idparada;
        final String descripcion;

        Stop(int idparada, String descripcion) {
            this.idparada = idparada;
            this.descripcion = descripcion;
        }
    }

    /** Cuerpo de la búsqueda: {action:"paradas", q}. */
    static String searchBody(String q) throws org.json.JSONException {
        return new JSONObject().put("action", "paradas").put("q", q == null ? "" : q.trim()).toString();
    }

    /** Resultados de la función (paradas[]), tolerante: lo ilegible da lista vacía. */
    static List<Stop> parseSearch(String body) {
        List<Stop> out = new ArrayList<>();
        try {
            JSONArray arr = new JSONObject(body).optJSONArray("paradas");
            if (arr == null) return out;
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                int id = o.optInt("idparada", 0);
                if (id > 0) out.add(new Stop(id, o.optString("descripcion", "Parada").trim()));
            }
        } catch (Exception ignored) {
            // lista vacía
        }
        return out;
    }

    /** ¿La función avisa de que son datos de prueba (aún sin cuenta EMTUSA)? */
    static boolean searchIsSimulated(String body) {
        try {
            return new JSONObject(body).optBoolean("simulado", false);
        } catch (Exception e) {
            return false;
        }
    }

    /** Paradas ya guardadas (filas de elder_bus_stops ordenadas por position). */
    static List<Stop> parseSaved(String body) {
        return parseSearch("{\"paradas\":" + (body == null || body.trim().isEmpty() ? "[]" : body) + "}");
    }

    /** Si se puede añadir: no repetida y por debajo del máximo. null = se puede, si no el motivo. */
    static String whyNotAdd(List<Stop> saved, int idparada) {
        for (Stop s : saved) {
            if (s.idparada == idparada) return "Esa parada ya está en la lista.";
        }
        if (saved.size() >= MAX) return "Ya hay " + MAX + " paradas: quita una para añadir otra.";
        return null;
    }

    /** Fila a subir (upsert por elder_id+idparada). position = al final. */
    static String upsertBody(String elderId, Stop s, int position) throws org.json.JSONException {
        return new JSONObject()
                .put("elder_id", elderId)
                .put("idparada", s.idparada)
                .put("descripcion", s.descripcion)
                .put("position", position)
                .toString();
    }

    /** Nombre de la parada sin la marca de prueba de la función simulada. */
    static String limpio(String descripcion) {
        return descripcion.replace(" (SIMULADO)", "").trim();
    }
}
