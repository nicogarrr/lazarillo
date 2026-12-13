package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.HashSet;
import java.util.Set;

/** Lista blanca familiar: normalización, coincidencia registrable y rechazo de suplantadores. */
public class WebAllowlistTest {

    @Test
    public void normalizaEntradasDeLaFamilia() {
        assertEquals("ejemplo.es", WebAllowlist.normalize("ejemplo.es"));
        assertEquals("ejemplo.es", WebAllowlist.normalize("  HTTPS://www.Ejemplo.ES/ruta?x=1 "));
        assertEquals("ejemplo.es", WebAllowlist.normalize("ejemplo.es:8443"));
        assertEquals("agenciatributaria.gob.es",
                WebAllowlist.normalize("sede.agenciatributaria.gob.es"));
        assertEquals("xn--espaa-rta.es", WebAllowlist.normalize("españa.es"));
    }

    @Test
    public void rechazaLoQueNoEsDominioSeguro() {
        assertNull(WebAllowlist.normalize(""));
        assertNull(WebAllowlist.normalize("sinpunto"));
        assertNull(WebAllowlist.normalize("https://caixabank.es@evil.com/"));
        assertNull(WebAllowlist.normalize("*.ejemplo.es"));
        assertNull(WebAllowlist.normalize("192.168.1.1"));
        assertNull(WebAllowlist.normalize("ftp://ejemplo.es"));
        // Un suplantador no se puede ni guardar en la lista.
        assertNull(WebAllowlist.normalize("caixabank-seguro.com"));
        assertNull(WebAllowlist.normalize("micaixabank-online.com"));
        // El banco oficial sí puede apuntarse (en llamada lo sigue cerrando WebRules).
        assertEquals("caixabank.es", WebAllowlist.normalize("www.caixabank.es"));
    }

    @Test
    public void coincidenciaSoloRegistrableYSubdominios() {
        Set<String> list = new HashSet<>();
        list.add("ejemplo.es");
        assertTrue(WebAllowlist.matches("ejemplo.es", list));
        assertTrue(WebAllowlist.matches("www.ejemplo.es", list));
        assertTrue(WebAllowlist.matches("a.b.ejemplo.es", list));
        assertFalse(WebAllowlist.matches("ejemplo.es.evil.com", list));
        assertFalse(WebAllowlist.matches("evilejemplo.es", list));
        assertFalse(WebAllowlist.matches("otro.es", list));
        assertFalse(WebAllowlist.matches(null, list));
        assertFalse(WebAllowlist.matches("ejemplo.es", new HashSet<>()));
    }

    @Test
    public void parseTodoONadaYTope() {
        assertEquals(2, WebAllowlist.parse("rtve.es\nelpais.com").size());
        assertNull(WebAllowlist.parse("rtve.es\ncaixabank-seguro.com"));
        StringBuilder many = new StringBuilder();
        for (int i = 0; i <= WebAllowlist.MAX_ENTRIES; i++) {
            many.append("sitio").append(i).append(".es\n");
        }
        assertNull(WebAllowlist.parse(many.toString()));
    }
}
