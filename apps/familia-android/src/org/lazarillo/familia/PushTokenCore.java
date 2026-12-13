package org.lazarillo.familia;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/**
 * Registro del token push FCM de este móvil (migración 028), tras flag
 * APAGADO por defecto.
 *
 * Hoy la app no lleva el SDK de Firebase (exige proyecto Firebase y
 * google-services.json: cuenta nueva, decisión de Nicolás), así que no
 * hay token que registrar y el sondeo de avisos sigue siendo el canal.
 * Esta pieza deja el registro cableado y probado para cuando exista:
 * {@link #REGISTRATION_ENABLED} a true + una fuente de token real
 * ({@link PushTokenRegistrar}) y el token sube a
 * rpc/lazarillo_register_push_token con la sesión del familiar. El
 * servidor solo enviará cuando además PUSH_REAL_CHANNEL esté encendido
 * (docs/CANAL-AVISO-REAL.md): registrar no enciende el canal.
 *
 * Lógica pura, sin Android: la misma validación que la RPC 028
 * (fail-closed) y decisión de cuándo registrar sin repetir en cada
 * arranque (se guarda el hash del último token registrado, nunca el
 * token en claro en preferencias).
 */
final class PushTokenCore {
    private PushTokenCore() {}

    /** Flag de registro: apagado hasta que haya Firebase y piloto. */
    static final boolean REGISTRATION_ENABLED = false;

    static final String PROVIDER_FCM = "fcm";
    static final String PLATFORM_ANDROID = "android";

    /** Misma forma que exige la RPC 028 para FCM: [A-Za-z0-9:_-]{20,1024}. */
    static boolean isValidFcmToken(String token) {
        if (token == null) return false;
        String t = token.trim();
        if (t.length() < 20 || t.length() > 1024) return false;
        for (int i = 0; i < t.length(); i++) {
            char c = t.charAt(i);
            boolean ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || c == ':' || c == '_' || c == '-';
            if (!ok) return false;
        }
        return true;
    }

    /**
     * ¿Toca registrar? Solo con flag encendido, nube y sesión de familiar
     * configuradas (sin sesión la RPC no sabe de quién es el token), token
     * con forma válida y distinto del último registrado en esta nube.
     */
    static boolean shouldRegister(boolean enabled, boolean cloudConfigured,
                                  boolean hasSession, String token,
                                  String lastRegisteredHash) {
        if (!enabled || !cloudConfigured || !hasSession) return false;
        if (!isValidFcmToken(token)) return false;
        return !tokenHash(token.trim()).equals(lastRegisteredHash);
    }

    /** SHA-256 en hex: para recordar qué token se registró sin guardarlo. */
    static String tokenHash(String token) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(token.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(digest.length * 2);
            for (byte b : digest) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    /** Cuerpo de rpc/lazarillo_register_push_token (token ya validado). */
    static String registerBody(String token) {
        return "{\"p_provider\":\"" + PROVIDER_FCM + "\",\"p_token\":\""
                + escapeJson(token.trim()) + "\",\"p_platform\":\""
                + PLATFORM_ANDROID + "\"}";
    }

    /** Cuerpo de rpc/lazarillo_unregister_push_token. */
    static String unregisterBody(String token) {
        return "{\"p_provider\":\"" + PROVIDER_FCM + "\",\"p_token\":\""
                + escapeJson(token.trim()) + "\"}";
    }

    private static String escapeJson(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
