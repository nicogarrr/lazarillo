package org.lazarillo.familia;

import org.json.JSONException;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Locale;

final class FamilyLinkPayload {
    static final int VERSION = 1;
    static final String TYPE = "lazarillo.family-link";
    static final String DEEP_LINK_PREFIX = "lazarilloos://familia?v=1&data=";

    private FamilyLinkPayload() {}

    static String build(String familyId, String familyName, String inviteCode,
                        String elderId, String elderName, String profile,
                        String supabaseUrl, String anonKey, String deviceClaimCode,
                        long createdAtMs) {
        String url = supabaseUrl == null ? "" : supabaseUrl.trim();
        if (!validSupabaseUrl(url)) {
            throw new IllegalArgumentException("URL de Supabase no válida");
        }
        if (!isPublicAnonKey(anonKey)) {
            throw new IllegalArgumentException("la clave debe ser la anon pública, nunca service_role");
        }
        JSONObject o = new JSONObject();
        try {
            o.put("v", VERSION);
            o.put("type", TYPE);
            o.put("family_id", safe(familyId));
            o.put("family_name", safe(familyName));
            o.put("invite_code", safe(inviteCode));
            o.put("elder_id", safe(elderId));
            o.put("elder_name", safe(elderName));
            o.put("profile", normalizeProfile(profile));
            o.put("supabase_url", url);
            o.put("supabase_anon_key", anonKey.trim());
            o.put("device_claim_code", safe(deviceClaimCode));
            o.put("created_at", createdAtMs);
        } catch (JSONException e) {
            throw new IllegalArgumentException(e);
        }
        return o.toString();
    }

    static String deepLink(String json) {
        return DEEP_LINK_PREFIX + base64Url(json);
    }

    static String shareText(String json) {
        return "LazarilloOS · datos de vinculación\n\n" + deepLink(json) + "\n\n" + json;
    }

    static boolean validSupabaseUrl(String url) {
        if (url == null) return false;
        return url.trim().matches("https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/?");
    }

    static boolean isPublicAnonKey(String key) {
        if (key == null) return false;
        String value = key.trim();
        if (value.length() < 20 || value.matches(".*\\s.*")) return false;
        String lower = value.toLowerCase(Locale.ROOT);
        if (lower.contains("service_role") || lower.contains("private_key")) return false;
        if (value.indexOf('.') >= 0) {
            String[] parts = value.split("\\.");
            if (parts.length == 3) {
                try {
                    byte[] raw = Base64.getUrlDecoder().decode(parts[1]);
                    JSONObject claims = new JSONObject(new String(raw, StandardCharsets.UTF_8));
                    if ("service_role".equals(claims.optString("role", ""))) return false;
                } catch (Exception e) {
                    return true;
                }
            }
        }
        return true;
    }

    static String normalizeProfile(String profile) {
        String value = profile == null ? "" : profile.trim().toLowerCase(Locale.ROOT);
        if ("medio".equals(value) || "avanzado".equals(value)) return value;
        return "esencial";
    }

    private static String base64Url(String text) {
        return Base64.getUrlEncoder().withoutPadding()
                .encodeToString(text.getBytes(StandardCharsets.UTF_8));
    }

    private static String safe(String value) {
        return value == null ? "" : value.trim();
    }
}
