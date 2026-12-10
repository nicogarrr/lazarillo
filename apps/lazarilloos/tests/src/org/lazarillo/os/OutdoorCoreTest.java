package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * Modo exterior (A2, 10 dic 2026): SALIDA de la geocerca 'home' + pérdida de
 * pulsera CONFIRMADA (no_fix/offline fresco) ≥ 5 min + fuera sostenido ≥ 5
 * min → GPS del móvil. La UWB en casa manda sobre el GPS; sin muestra GPS
 * apta nunca se declara nada; sin zona home la función está apagada.
 *
 * Incluye la cobertura pedida por la auditoría del 10 dic 2026: GPS de 31
 * min (vencido) y GPS impreciso no evalúan la geocerca de exterior
 * (fixAptoParaExterior), "desconocido" no es "pérdida confirmada", arranque
 * fuera no declara al instante, y retirar la zona home apaga el modo aunque
 * viniera restaurado como exterior.
 */
public class OutdoorCoreTest {

    private static final long T0 = 1_700_000_000_000L;
    private static final long L = OutdoorCore.TAG_LOST_MS;

    @Test
    public void fixAptoExigeFrescuraYPrecision() {
        // Fresco y preciso: vale.
        assertTrue(OutdoorCore.fixAptoParaExterior(5 * 60_000L, true, 12f));
        assertTrue(OutdoorCore.fixAptoParaExterior(OutdoorCore.FIX_MAX_AGE_MS, true, 100f));
        // 31 min sin fix: vencido, no evalúa geocerca de exterior.
        assertFalse(OutdoorCore.fixAptoParaExterior(31 * 60_000L, true, 12f));
        // GPS impreciso (red, kilómetros): no evalúa aunque sea fresco.
        assertFalse(OutdoorCore.fixAptoParaExterior(60_000L, true, 1500f));
        assertFalse(OutdoorCore.fixAptoParaExterior(60_000L, false, 0f));
    }

    @Test
    public void dentroDeCasaNuncaEsExterior() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_PERDIDA, T0));
        assertFalse(o.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_PERDIDA, T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void fueraConPulseraVivaNoEsExterior() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_OK, T0);
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_OK, T0 + 10 * 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void salidaConPerdidaConfirmadaDeclaraExterior() {
        OutdoorCore o = new OutdoorCore();
        // En casa con pulsera viva.
        o.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_OK, T0);
        // Sale: el fix lo ve fuera y la pulsera pasa a no_fix confirmado.
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + 60_000L));
        // A los 4 min aún no: faltan los dos temporizadores.
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + 5 * 60_000L));
        // A los 5 min de fuera sostenido Y pérdida confirmada: exterior.
        assertTrue(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + 60_000L + L));
        assertTrue(o.esExterior());
        assertEquals(T0 + 60_000L + L, o.exteriorDesdeMs());
        // Estable en ticks siguientes.
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA,
                T0 + 60_000L + L + 30_000L));
        assertTrue(o.esExterior());
    }

    @Test
    public void tagDesconocidaNuncaActivaExterior() {
        // Sin pulsera, fetch fallido o dato caducado: NO es pérdida confirmada
        // y el exterior jamás se activa por mucho tiempo que pase.
        OutdoorCore o = new OutdoorCore();
        o.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_OK, T0);
        for (int i = 1; i <= 10; i++) {
            assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_DESCONOCIDA,
                    T0 + i * 10 * 60_000L));
        }
        assertFalse(o.esExterior());
    }

    @Test
    public void arranqueFueraSinEntradaPreviaNoDeclaraAlInstante() {
        // Estado inicial desconocido (arranque fuera): no es una salida
        // observada. Aunque la pérdida de pulsera esté confirmada, hacen
        // falta los 5 min de fuera sostenido.
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0));
        assertFalse(o.esExterior());
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + 4 * 60_000L));
        assertTrue(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void politicaDeReinicioDentroPersistidoYLuegoFuera() {
        // Antes del reinicio estábamos dentro (persistido); el primer fix
        // fresco tras el reinicio es fuera: cuenta como salida observada,
        // pero la activación sigue exigiendo los dos temporizadores.
        OutdoorCore o = new OutdoorCore();
        o.restaurar(1, -1, -1, false, -1);
        assertFalse(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0));
        assertFalse(o.esExterior());
        assertTrue(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void laVueltaACasaApagaElModo() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0);
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + L);
        assertTrue(o.esExterior());
        assertTrue(o.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_PERDIDA, T0 + L + 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void laPulseraRecuperadaApagaElModoAunqueElGpsDigaFuera() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0);
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + L);
        assertTrue(o.esExterior());
        // GPS clavado fuera al volver: la UWB manda y apaga el modo.
        assertTrue(o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_OK, T0 + L + 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void sinMuestraGpsNoSeDeclaraNada() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(OutdoorCore.FENCE_SIN_MUESTRA, OutdoorCore.TAG_PERDIDA, T0));
        assertFalse(o.evaluar(OutdoorCore.FENCE_SIN_MUESTRA, OutdoorCore.TAG_PERDIDA,
                T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
        // Con el modo ya activo, perder el GPS lo conserva (histéresis).
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + 40 * 60_000L);
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA,
                T0 + 40 * 60_000L + L);
        assertTrue(o.esExterior());
        assertFalse(o.evaluar(OutdoorCore.FENCE_SIN_MUESTRA, OutdoorCore.TAG_PERDIDA,
                T0 + 41 * 60_000L + L));
        assertTrue(o.esExterior());
    }

    @Test
    public void sinZonaHomeApagaElModoAunqueVinieraRestaurado() {
        // Retirada de home con exterior restaurado (auditoría 10 dic): el
        // modo NO se conserva indefinidamente, se desactiva.
        OutdoorCore o = new OutdoorCore();
        o.restaurar(0, T0, T0, true, T0 + L);
        assertTrue(o.esExterior());
        assertTrue(o.evaluar(OutdoorCore.FENCE_SIN_ZONA, OutdoorCore.TAG_PERDIDA,
                T0 + 2 * L));
        assertFalse(o.esExterior());
        assertEquals(-1, o.dentroCasa());
    }

    @Test
    public void elEstadoPersistidoSobreviveAlReinicio() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0);
        o.evaluar(OutdoorCore.FENCE_FUERA, OutdoorCore.TAG_PERDIDA, T0 + L);
        assertTrue(o.esExterior());

        OutdoorCore r = new OutdoorCore();
        r.restaurar(o.dentroCasa(), o.fueraDesdeMs(), o.tagPerdidaDesdeMs(),
                o.esExterior(), o.exteriorDesdeMs());
        assertTrue(r.esExterior());
        assertEquals(o.exteriorDesdeMs(), r.exteriorDesdeMs());
        assertTrue(r.evaluar(OutdoorCore.FENCE_DENTRO, OutdoorCore.TAG_PERDIDA,
                T0 + L + 90_000L));
        assertFalse(r.esExterior());
    }

    @Test
    public void restaurarModoCasaIgnoraLaMarcaDeExterior() {
        OutdoorCore r = new OutdoorCore();
        r.restaurar(1, -1, -1, false, T0);
        assertFalse(r.esExterior());
        assertEquals(-1, r.exteriorDesdeMs());
    }
}
