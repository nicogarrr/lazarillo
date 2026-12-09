package org.lazarillo.os;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Perfiles de simplificación Esencial / Medio / Avanzado (diseño v2.5, 8 dic 2026,
 * confirmado por Nico). Java puro, sin Android, para probarlo en la JVM.
 *
 * Regla fija del diseño: el perfil solo cambia lo que el mayor VE y TOCA
 * (fichas, columnas, tamaño de letra, antirrebote). El botón AYUDA/SOS, el
 * motor de alertas, la pulsera, la marca [Lazarillo SIMULADO] y el 112 opt-in
 * (apagado por defecto, simulado) funcionan IGUAL en los tres perfiles; aquí
 * no aparecen porque ningún perfil puede apagarlos ni recortarlos.
 *
 * resolve(perfil, overrides) devuelve la configuración efectiva. overrides es
 * el jsonb elders.profile_overrides de la migración 007:
 *   {"tiles":{"bank":true,"whatsapp":false},
 *    "font_scale":1.2,
 *    "inactivity_hours":10,
 *    "extra_apps":["com.facebook.katana"],
 *    "google_account":true,
 *    "confirm_tap":true}
 *
 * google_account (9 dic 2026, Nico): la familia activó el flujo OPCIONAL de
 * cuenta Google en la ventana de mantenimiento (scripts/add_google_account.sh)
 * para las apps de España que la necesitan (Cl@ve, tarjeta sanitaria). Es un
 * dato para la app Familia y la documentación; aquí no cambia fichas ni la
 * lista blanca, y Play Store sigue fuera del kiosk siempre (KioskPackages).
 *
 * confirm_tap (9 dic 2026, hilo de usuarios de LazarilloOS): si es true, abrir
 * una app desde una ficha pide un SEGUNDO toque de confirmación, por encima
 * del antirrebote (launchDebounceMs). Pensado para mayores con poco tacto
 * fino que activan cosas sin querer. Apagado por defecto.
 */
final class ProfileDefaults {
    static final String ESENCIAL = "esencial";
    static final String MEDIO = "medio";
    static final String AVANZADO = "avanzado";

    /** Orden fijo de las fichas en pantalla (sin "sos": Tile la añade siempre la última). */
    static final String[] TILE_ORDER = {
            "phone", "photos", "camera", "radio", "whatsapp", "messages", "bank", "maps", "more_apps"};

    /** Fichas que la familia puede encender/apagar sobre el perfil. phone/photos/sos, nunca. */
    static final String[] TOGGLEABLE = {
            "camera", "radio", "whatsapp", "messages", "bank", "maps", "more_apps"};

    /** WhatsApp en Avanzado: lista blanca de "Más apps" (Nico, 8 dic 2026 18:34). */
    static final String PKG_FACEBOOK = "com.facebook.katana";

    static final class Config {
        final String profile;
        int columns;
        float tileTextSp;
        long launchDebounceMs;
        /** Umbral del aviso de "inactividad del móvil" a la familia (único umbral que cambia). */
        int inactivityHours;
        /** Fichas visibles en orden (sin "sos"). */
        final List<String> tiles = new ArrayList<>();
        /** Paquetes permitidos en "Más apps": lista blanca de la familia; NUNCA una tienda. */
        final List<String> whitelist = new ArrayList<>();
        /** Flujo opcional de cuenta Google activado por la familia (ventana de mantenimiento). */
        boolean googleAccount;
        /** Segundo toque de confirmación para abrir apps (adicional al antirrebote). */
        boolean confirmTap;

        Config(String profile) {
            this.profile = profile;
        }
    }

    /** Cualquier valor desconocido (vacío, null, error de tecleo) cae en Esencial. */
    static String normalize(String profile) {
        if (MEDIO.equals(profile) || AVANZADO.equals(profile)) return profile;
        return ESENCIAL;
    }

    /** Visibilidad base de una ficha en un perfil, o null si la tecla no existe. */
    static Boolean defaultTile(String profile, String key) {
        switch (normalize(profile)) {
            case ESENCIAL:
                switch (key) {
                    case "phone": case "photos": case "radio": return Boolean.TRUE;
                    case "camera": case "whatsapp": case "messages":
                    case "bank": case "maps": case "more_apps": return Boolean.FALSE;
                    default: return null;
                }
            case MEDIO:
                switch (key) {
                    case "phone": case "photos": case "camera":
                    case "radio": case "whatsapp": case "messages": return Boolean.TRUE;
                    case "bank": case "maps": case "more_apps": return Boolean.FALSE;
                    default: return null;
                }
            default: // AVANZADO
                switch (key) {
                    case "phone": case "photos": case "camera": case "radio":
                    case "whatsapp": case "messages": case "bank": case "maps":
                    case "more_apps": return Boolean.TRUE;
                    default: return null;
                }
        }
    }

    static Config resolve(String profile, JSONObject overrides) {
        String p = normalize(profile);
        Config cfg = new Config(p);
        switch (p) {
            case ESENCIAL:
                cfg.columns = 1;
                cfg.tileTextSp = 28f;
                cfg.launchDebounceMs = 900L;
                cfg.inactivityHours = 6;
                break;
            case MEDIO:
                cfg.columns = 2;
                cfg.tileTextSp = 22f;
                cfg.launchDebounceMs = 600L;
                cfg.inactivityHours = 8;
                break;
            default:
                cfg.columns = 3;
                cfg.tileTextSp = 18f;
                cfg.launchDebounceMs = 300L;
                cfg.inactivityHours = 12;
                if (AVANZADO.equals(p)) {
                    // Facebook: app permitida por la familia en Avanzado (Nico, 8 dic 2026).
                    cfg.whitelist.add(PKG_FACEBOOK);
                }
                break;
        }
        for (String key : TILE_ORDER) {
            if (Boolean.TRUE.equals(defaultTile(p, key))) cfg.tiles.add(key);
        }

        if (overrides == null) return cfg;

        JSONObject tiles = overrides.optJSONObject("tiles");
        if (tiles != null) {
            for (String key : TOGGLEABLE) {
                if (!tiles.has(key)) continue;
                boolean on = tiles.optBoolean(key, cfg.tiles.contains(key));
                if (on && !cfg.tiles.contains(key)) {
                    cfg.tiles.add(key);
                } else if (!on) {
                    cfg.tiles.remove(key);
                }
            }
            // Reordenar según TILE_ORDER tras los cambios.
            List<String> ordered = new ArrayList<>();
            for (String key : TILE_ORDER) {
                if (cfg.tiles.contains(key)) ordered.add(key);
            }
            cfg.tiles.clear();
            cfg.tiles.addAll(ordered);
        }

        double fontScale = overrides.optDouble("font_scale", 1.0);
        if (fontScale > 0) {
            if (fontScale < 0.8) fontScale = 0.8;
            if (fontScale > 1.5) fontScale = 1.5;
            cfg.tileTextSp = Math.round(cfg.tileTextSp * fontScale * 10f) / 10f;
        }

        int inact = overrides.optInt("inactivity_hours", -1);
        if (inact >= 0) cfg.inactivityHours = inact;

        JSONArray extra = overrides.optJSONArray("extra_apps");
        if (extra != null) {
            for (int i = 0; i < extra.length(); i++) {
                String pkg = extra.optString(i, "").trim();
                if (!pkg.isEmpty() && !cfg.whitelist.contains(pkg)) cfg.whitelist.add(pkg);
            }
        }
        cfg.googleAccount = overrides.optBoolean("google_account", false);
        cfg.confirmTap = overrides.optBoolean("confirm_tap", false);
        return cfg;
    }
}
