/*
 * Adaptado de AbueloOS v0.3.0 (htsecurity/movil-abuelos, commit 0f4425b,
 * MIT; ver NOTICE) con las mejoras LazarilloOs del informe de importación:
 * apagado por defecto en dispositivos ya desplegados y lista blanca
 * familiar opcional además del antibanco.
 */
package org.lazarillo.os;

import java.util.Locale;
import java.util.Set;

/**
 * Reglas puras del navegador INTERNET antes de abrir ningún WebView:
 * flag apagado por defecto (la familia lo activa), lista blanca familiar
 * opcional, antibanco falso por similitud con dominios bancarios conocidos
 * y bloqueo de webs bancarias durante una llamada y 2 min después (el
 * patrón clásico de la estafa telefónica). Sin tipos Android.
 * El registro de bloqueos guarda solo el motivo, nunca el contenido.
 */
final class BrowserPolicy {

    /** Apagado por defecto: en un móvil ya desplegado nada cambia hasta que la familia lo encienda. */
    static final boolean ENABLED_BY_DEFAULT = false;
    static final long BANK_BLOCK_AFTER_CALL_MS = 2L * 60_000L;

    enum Decision { ALLOW, BLOCK_DISABLED, BLOCK_NOT_ALLOWLISTED, BLOCK_BANK_LOOKALIKE, BLOCK_BANK_DURING_CALL }

    private BrowserPolicy() {}

    /**
     * @param enabled       flag familiar (false = navegador apagado)
     * @param host          host ya extraído de la URL, en minúsculas
     * @param allowlist     lista blanca familiar; vacía = sin lista blanca
     * @param bankHosts     dominios bancarios legítimos conocidos
     * @param callEndedAgoMs ms desde que acabó la última llamada; -1 = en llamada ahora;
     *                       Long.MAX_VALUE = sin llamada reciente
     */
    static Decision decide(boolean enabled, String host, Set<String> allowlist,
                           Set<String> bankHosts, long callEndedAgoMs) {
        if (!enabled) return Decision.BLOCK_DISABLED;
        String h = host == null ? "" : host.toLowerCase(Locale.ROOT).trim();
        if (h.isEmpty()) return Decision.BLOCK_NOT_ALLOWLISTED;
        boolean isBank = false;
        if (bankHosts != null) {
            for (String bank : bankHosts) {
                if (h.equals(bank) || h.endsWith("." + bank)) { isBank = true; break; }
            }
        }
        if (!isBank && bankHosts != null && looksLikeBank(h, bankHosts)) {
            return Decision.BLOCK_BANK_LOOKALIKE;
        }
        if (isBank && (callEndedAgoMs < 0 || callEndedAgoMs < BANK_BLOCK_AFTER_CALL_MS)) {
            return Decision.BLOCK_BANK_DURING_CALL;
        }
        if (allowlist != null && !allowlist.isEmpty() && !allowlist.contains(h)) {
            return Decision.BLOCK_NOT_ALLOWLISTED;
        }
        return Decision.ALLOW;
    }

    /** Similitud peligrosa: contiene el nombre del banco sin ser su dominio, o difiere en 1 letra. */
    static boolean looksLikeBank(String host, Set<String> bankHosts) {
        for (String bank : bankHosts) {
            String name = bank.split("\\.")[0];
            if (name.length() >= 4 && host.contains(name) && !host.equals(bank)
                    && !host.endsWith("." + bank)) {
                return true;
            }
            if (editDistance(host, bank) == 1) return true;
        }
        return false;
    }

    static int editDistance(String a, String b) {
        int[][] d = new int[a.length() + 1][b.length() + 1];
        for (int i = 0; i <= a.length(); i++) d[i][0] = i;
        for (int j = 0; j <= b.length(); j++) d[0][j] = j;
        for (int i = 1; i <= a.length(); i++) {
            for (int j = 1; j <= b.length(); j++) {
                int cost = a.charAt(i - 1) == b.charAt(j - 1) ? 0 : 1;
                d[i][j] = Math.min(Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1),
                        d[i - 1][j - 1] + cost);
            }
        }
        return d[a.length()][b.length()];
    }
}
