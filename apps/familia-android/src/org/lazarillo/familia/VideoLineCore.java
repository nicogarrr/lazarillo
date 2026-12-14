/*
 * Videollamadas familiares: portado de AbueloOS 3.4 (htsecurity/movil-abuelos,
 * commit 6267447) y adaptado a Lazarillo (paquete, nube propia y flag apagado
 * por defecto). AbueloOS es MIT: Copyright (c) 2026 AbueloOS contributors;
 * licencia completa en LICENSES/AbueloOS-MIT.txt de este repo.
 */
package org.lazarillo.familia;

/** Lógica pura de las claves de videollamada (sin Android): testeable en JVM. */
final class VideoLineCore {
    private VideoLineCore() {}

    /** HMAC-SHA256 en base64url sin relleno; deriva ids y ámbitos de una clave. */
    static String hash(String secret, String purpose) {
        try {
            javax.crypto.Mac m = javax.crypto.Mac.getInstance("HmacSHA256");
            m.init(new javax.crypto.spec.SecretKeySpec(
                    secret.getBytes(java.nio.charset.StandardCharsets.UTF_8), "HmacSHA256"));
            return java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(
                    m.doFinal(purpose.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    /** Clave de canal/cifrado derivada de la clave personal (base64 estándar, lo lee el JS). */
    static String derive(String code, String purpose) throws Exception {
        javax.crypto.Mac mac = javax.crypto.Mac.getInstance("HmacSHA256");
        mac.init(new javax.crypto.spec.SecretKeySpec(
                code.getBytes(java.nio.charset.StandardCharsets.UTF_8), "HmacSHA256"));
        return java.util.Base64.getEncoder().encodeToString(mac.doFinal(
                ("family-video-v1/" + purpose).getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    }

    /** Clave personal: 24 caracteres sin ambiguos (sin I, O, 0 ni 1), distinta por persona. */
    static boolean validToken(String token) {
        return token != null && token.matches("[A-HJ-NP-Z2-9]{24}");
    }

    static String token() {
        byte[] raw = new byte[24]; new java.security.SecureRandom().nextBytes(raw);
        StringBuilder s = new StringBuilder();
        for (byte b : raw) s.append("ABCDEFGHJKLMNPQRSTUVWXYZ23456789".charAt(b & 31));
        return s.toString();
    }

    /**
     * Ámbito al que queda atado un vínculo: nube HTTPS + clave pública + mayor.
     * Sin nube o sin mayor devuelve "" (fail-closed: ningún vínculo vale).
     * En AbueloOS el ámbito se derivaba del código de vinculación remota; en
     * Lazarillo no existe ese código, así que el vínculo muere solo si cambia
     * la nube o el mayor. La clave personal de 24 caracteres sigue siendo el
     * secreto que protege el canal.
     */
    static String scope(String base, String anon, String owner) {
        if (owner == null || owner.isEmpty() || anon == null || anon.isEmpty()
                || base == null || !base.startsWith("https://")) return "";
        return hash(base.replaceAll("/+$", "") + "/" + owner, "lazarillo-line-v1");
    }
}
