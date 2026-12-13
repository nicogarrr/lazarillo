package org.lazarillo.os;

import java.net.IDN;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Set;

/**
 * Lista blanca familiar opcional del navegador INTERNET (mejora LazarilloOs
 * sobre AbueloOS v0.3.0): dominios registrables que la familia apunta en el
 * panel con PIN. Puro (sin android.*) para test JVM.
 *
 * La lista nunca autoriza un suplantador ni un banco en llamada: eso lo
 * decide WebRules.judge antes de mirar la lista, y normalize() rechaza
 * guardar un dominio que el antibanco clasifica como suplantador.
 */
final class WebAllowlist {
    static final int MAX_ENTRIES = 50;

    private WebAllowlist() {}

    /**
     * Una entrada escrita por la familia → dominio registrable normalizado
     * (minúsculas, sin esquema/ruta/puerto, IDN a punycode), o null si no es
     * un dominio válido o es un suplantador. userinfo se rechaza, no se limpia.
     */
    static String normalize(String raw) {
        if (raw == null) return null;
        String s = raw.trim().toLowerCase(Locale.ROOT);
        if (s.isEmpty() || s.contains("@") || s.contains(" ") || s.contains("*")) return null;
        int scheme = s.indexOf("://");
        if (scheme >= 0) {
            String sch = s.substring(0, scheme);
            if (!sch.equals("https") && !sch.equals("http")) return null;
            s = s.substring(scheme + 3);
        }
        int cut = s.length();
        for (char c : new char[]{'/', '?', '#'}) {
            int i = s.indexOf(c);
            if (i >= 0 && i < cut) cut = i;
        }
        s = s.substring(0, cut);
        int port = s.lastIndexOf(':');
        if (port >= 0) s = s.substring(0, port);
        while (s.endsWith(".")) s = s.substring(0, s.length() - 1);
        if (s.isEmpty() || s.startsWith(".") || s.contains("..")) return null;
        try {
            s = IDN.toASCII(s, IDN.ALLOW_UNASSIGNED);
        } catch (IllegalArgumentException e) {
            return null;
        }
        String[] labels = s.split("\\.");
        if (labels.length < 2) return null;
        for (String label : labels) {
            if (label.isEmpty() || label.length() > 63
                    || label.startsWith("-") || label.endsWith("-")
                    || !label.matches("[a-z0-9-]+")) return null;
        }
        String tld = labels[labels.length - 1];
        if (tld.length() < 2 || tld.matches("[0-9]+")) return null; // ni IP ni TLD numérico
        String registrable = WebRules.registrable(s);
        if (registrable == null) return null;
        if (WebRules.lookalike(registrable) != WebRules.Look.NONE) return null;
        return registrable;
    }

    /** Texto del panel (una entrada por línea o separadas por comas) → lista válida o null si alguna falla. */
    static Set<String> parse(String text) {
        Set<String> out = new LinkedHashSet<>();
        if (text == null) return out;
        for (String part : text.split("[\\n,;]+")) {
            if (part.trim().isEmpty()) continue;
            String entry = normalize(part);
            if (entry == null) return null;
            out.add(entry);
            if (out.size() > MAX_ENTRIES) return null;
        }
        return out;
    }

    /** Host dentro de la lista: el dominio registrable o un subdominio suyo, nunca un parecido. */
    static boolean matches(String host, Set<String> entries) {
        if (host == null || entries == null || entries.isEmpty()) return false;
        String h = host.toLowerCase(Locale.ROOT);
        while (h.endsWith(".")) h = h.substring(0, h.length() - 1);
        for (String entry : entries) {
            if (h.equals(entry) || h.endsWith("." + entry)) return true;
        }
        return false;
    }

    static String join(Set<String> entries) {
        return entries == null ? "" : String.join("\n", entries);
    }
}
