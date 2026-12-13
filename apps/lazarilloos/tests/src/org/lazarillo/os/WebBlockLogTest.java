package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.Map;

/** Registro de bloqueos sin contenido: categorías y horas, nunca URL/host/búsqueda. */
public class WebBlockLogTest {
    private static final long NOW = 1_800_000_000_000L;

    @Test
    public void soloCategoriasSinContenido() {
        String log = "";
        log = WebBlockLog.append(log, NOW, WebBlockLog.categoryOf(WebRules.Verdict.LOOKALIKE_BANK),
                WebBlockLog.Origin.REDIRECCION, false, WebRules.Call.NONE);
        log = WebBlockLog.append(log, NOW, WebBlockLog.categoryOf(WebRules.Verdict.NOT_ALLOWLISTED),
                WebBlockLog.Origin.BUSQUEDA, true, WebRules.Call.NONE);
        log = WebBlockLog.append(log, NOW, WebBlockLog.categoryOf(WebRules.Verdict.IN_CALL),
                WebBlockLog.Origin.TILE, false, WebRules.Call.NOW);
        assertEquals(3, WebBlockLog.size(log));
        // Nada que identifique la página puede estar en el registro.
        for (String forbidden : new String[]{"http", "caixabank", "evil", ".es", ".com", "q="}) {
            assertFalse("contenido filtrado: " + forbidden, log.contains(forbidden));
        }
        Map<WebBlockLog.Category, Integer> counts = WebBlockLog.counts(log, NOW, 7);
        assertEquals(Integer.valueOf(1), counts.get(WebBlockLog.Category.SUPLANTADOR_BANCO));
        assertEquals(Integer.valueOf(1), counts.get(WebBlockLog.Category.FUERA_DE_LISTA));
        assertEquals(Integer.valueOf(1), counts.get(WebBlockLog.Category.BANCO_EN_LLAMADA));
    }

    @Test
    public void anunciosSilenciososNoSeRegistran() {
        assertNull(WebBlockLog.categoryOf(WebRules.Verdict.AD));
        assertNull(WebBlockLog.categoryOf(WebRules.Verdict.LOAD));
        assertNull(WebBlockLog.categoryOf(WebRules.Verdict.UPGRADE));
    }

    @Test
    public void anilloYRetencion() {
        String log = "";
        for (int i = 0; i < 250; i++) {
            log = WebBlockLog.append(log, NOW + i, WebBlockLog.Category.OTRA_APP,
                    WebBlockLog.Origin.TILE, false, WebRules.Call.NONE);
        }
        assertEquals(WebBlockLog.MAX_EVENTS, WebBlockLog.size(log));
        String old = WebBlockLog.append("", NOW - 31L * 24 * 60 * 60 * 1000,
                WebBlockLog.Category.OTRA_APP, WebBlockLog.Origin.TILE, false, WebRules.Call.NONE);
        assertEquals(0, WebBlockLog.size(WebBlockLog.prune(old, NOW)));
        assertTrue(WebBlockLog.counts(log, NOW + 250, 7)
                .get(WebBlockLog.Category.OTRA_APP) == WebBlockLog.MAX_EVENTS);
    }
}
