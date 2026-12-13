package org.lazarillo.os;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Registro local de bloqueos del navegador, SIN contenido (mejora LazarilloOs):
 * solo instante, categoría, origen, modo y estado de llamada. La API no acepta
 * URL, host, ruta ni búsqueda, así que no pueden filtrarse ni por descuido.
 * Vive solo en el móvil (LazarilloStore); no se sube a la nube. Anillo de
 * MAX_EVENTS y MAX_AGE_MS. Puro (sin android.*) para test JVM.
 */
final class WebBlockLog {
    static final int MAX_EVENTS = 200;
    static final long MAX_AGE_MS = 30L * 24 * 60 * 60 * 1000;

    enum Category {
        SUPLANTADOR_BANCO, SUPLANTADOR_OTRO, BANCO_EN_LLAMADA, BANCO_TRAS_LLAMADA,
        FUERA_DE_LISTA, DESCARGA, NO_SEGURO, OTRA_APP
    }

    enum Origin { TILE, REDIRECCION, FRAME, BUSQUEDA }

    private WebBlockLog() {}

    /** Categoría de un veredicto, o null si no se registra (carga, anuncio silencioso…). */
    static Category categoryOf(WebRules.Verdict v) {
        if (v == null) return null;
        switch (v) {
            case LOOKALIKE_BANK: return Category.SUPLANTADOR_BANCO;
            case LOOKALIKE_OTHER: return Category.SUPLANTADOR_OTRO;
            case IN_CALL: return Category.BANCO_EN_LLAMADA;
            case AFTER_CALL: return Category.BANCO_TRAS_LLAMADA;
            case NOT_ALLOWLISTED: return Category.FUERA_DE_LISTA;
            case DOWNLOAD: return Category.DESCARGA;
            case NOT_SECURE: return Category.NO_SEGURO;
            case OTHER_APP:
            case WHATSAPP: return Category.OTRA_APP;
            default: return null; // LOAD, UPGRADE, AD (silencioso)
        }
    }

    /**
     * Añade un evento al registro codificado y poda por edad/tope.
     * Formato por línea: instante|categoría|origen|modo|llamada (solo enums y hora).
     */
    static String append(String encoded, long nowMs, Category category, Origin origin,
                         boolean allowlistMode, WebRules.Call call) {
        if (category == null) return prune(encoded, nowMs);
        List<String> lines = lines(prune(encoded, nowMs));
        lines.add(nowMs + "|" + category.name() + "|" + origin.name() + "|"
                + (allowlistMode ? "lista_blanca" : "protegido") + "|"
                + (call == null ? "sin_llamada" : call.name().toLowerCase(java.util.Locale.ROOT)));
        while (lines.size() > MAX_EVENTS) lines.remove(0);
        return String.join("\n", lines);
    }

    static String prune(String encoded, long nowMs) {
        List<String> kept = new ArrayList<>();
        for (String line : lines(encoded)) {
            long at = timestampOf(line);
            if (at > 0 && nowMs - at <= MAX_AGE_MS) kept.add(line);
        }
        while (kept.size() > MAX_EVENTS) kept.remove(0);
        return String.join("\n", kept);
    }

    /** Contadores por categoría de los últimos days días (para el panel familia, con PIN). */
    static Map<Category, Integer> counts(String encoded, long nowMs, int days) {
        Map<Category, Integer> out = new LinkedHashMap<>();
        long since = nowMs - days * 24L * 60 * 60 * 1000;
        for (String line : lines(encoded)) {
            String[] parts = line.split("\\|");
            if (parts.length < 2 || timestampOf(line) < since) continue;
            try {
                Category c = Category.valueOf(parts[1]);
                out.put(c, out.getOrDefault(c, 0) + 1);
            } catch (IllegalArgumentException ignored) {
                // línea corrupta: se ignora, nunca se inventa un evento
            }
        }
        return out;
    }

    static int size(String encoded) {
        return lines(encoded).size();
    }

    private static List<String> lines(String encoded) {
        List<String> out = new ArrayList<>();
        if (encoded == null) return out;
        for (String line : encoded.split("\n")) {
            if (!line.trim().isEmpty()) out.add(line.trim());
        }
        return out;
    }

    private static long timestampOf(String line) {
        int bar = line.indexOf('|');
        if (bar <= 0) return -1;
        try {
            return Long.parseLong(line.substring(0, bar));
        } catch (NumberFormatException e) {
            return -1;
        }
    }
}
