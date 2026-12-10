package org.lazarillo.familia;

import java.util.Locale;

/**
 * Reglas puras de la pantalla «Conexión con los móviles» (sin Android ni red, testable en JVM).
 *
 * La contraseña ya no se precarga en los campos: si el familiar la deja en blanco se
 * conserva la guardada, pero solo mientras no cambie el email ni la dirección de la nube.
 * Cambiar cualquiera de los dos exige escribir la nueva contraseña. Con email vacío se
 * mantiene el modo legado sin login (la clave anon sola), aunque cambie la dirección.
 */
final class CredentialsHelper {
    private CredentialsHelper() {}

    static final class PasswordDecision {
        final boolean ok;
        /** Contraseña que debe guardarse: la escrita, la guardada reutilizada o "". */
        final String password;
        /** true cuando el campo vino vacío, el login cambió y hace falta escribirla. */
        final boolean needsNew;

        private PasswordDecision(boolean ok, String password, boolean needsNew) {
            this.ok = ok;
            this.password = password;
            this.needsNew = needsNew;
        }
    }

    /** Normaliza la dirección igual que FamilyStore: sin barras finales, sin /rest/v1, con https. */
    static String normalizeUrl(String raw) {
        String url = raw == null ? "" : raw.trim();
        while (url.endsWith("/")) url = url.substring(0, url.length() - 1);
        if (url.endsWith("/rest/v1")) url = url.substring(0, url.length() - "/rest/v1".length());
        if (!url.isEmpty() && !url.contains("://")) url = "https://" + url;
        return url;
    }

    /**
     * Decide qué contraseña guardar.
     *
     * @param typedPassword  lo escrito ahora ("" si se dejó en blanco)
     * @param storedPassword la que ya tenía la app ("" si no hay)
     * @param typedEmail     email del formulario
     * @param storedEmail    email guardado
     * @param typedUrl       dirección del formulario
     * @param storedUrl      dirección guardada
     */
    static PasswordDecision resolvePassword(String typedPassword, String storedPassword,
                                            String typedEmail, String storedEmail,
                                            String typedUrl, String storedUrl) {
        String typed = typedPassword == null ? "" : typedPassword.trim();
        if (!typed.isEmpty()) return new PasswordDecision(true, typed, false);

        String email = typedEmail == null ? "" : typedEmail.trim();
        if (email.isEmpty()) {
            // Sin email no hay login: modo legado aunque haya una contraseña guardada.
            return new PasswordDecision(true, "", false);
        }

        String stored = storedPassword == null ? "" : storedPassword;
        boolean sameEmail = normalizeEmail(email).equals(normalizeEmail(storedEmail));
        boolean sameUrl = normalizeUrl(typedUrl).equals(normalizeUrl(storedUrl));
        if (!stored.isEmpty() && sameEmail && sameUrl) {
            return new PasswordDecision(true, stored, false);
        }
        return new PasswordDecision(false, "", true);
    }

    /** Email comparable (trim + minúsculas); solo para mensajes y comprobaciones de UI. */
    static String normalizeEmail(String email) {
        return email == null ? "" : email.trim().toLowerCase(Locale.ROOT);
    }
}
