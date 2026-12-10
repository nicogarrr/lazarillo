package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * Modo exterior (A2, 10 dic 2026): geocerca de salida 'home' + pulsera sin
 * posición ≥ 5 min → GPS del móvil. La UWB en casa manda sobre el GPS y sin
 * muestra GPS usable nunca se declara nada.
 */
public class OutdoorCoreTest {

    private static final long T0 = 1_700_000_000_000L;

    @Test
    public void sinSalidaDeGeocercaNuncaEsExterior() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(true, false, T0));
        assertFalse(o.evaluar(true, false, T0 + 10 * 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void salidaConPulseraVivaNoEsExterior() {
        OutdoorCore o = new OutdoorCore();
        assertFalse(o.evaluar(false, true, T0));
        assertFalse(o.evaluar(false, true, T0 + 10 * 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void salidaYPulseraPerdidaCincoMinutosDeclaraExterior() {
        OutdoorCore o = new OutdoorCore();
        // La pulsera pasa a no_fix estando aún dentro: arranca el contador.
        o.evaluar(true, false, T0);
        // Sale de casa a los 2 min: aún no son 5.
        assertFalse(o.evaluar(false, false, T0 + 2 * 60_000L));
        assertFalse(o.esExterior());
        // A los 5 min exactos de pulsera perdida: exterior.
        assertTrue(o.evaluar(false, false, T0 + OutdoorCore.TAG_LOST_MS));
        assertTrue(o.esExterior());
        assertEquals(T0 + OutdoorCore.TAG_LOST_MS, o.exteriorDesdeMs());
        // Estable: no vuelve a "cambiar" en ticks siguientes.
        assertFalse(o.evaluar(false, false, T0 + OutdoorCore.TAG_LOST_MS + 30_000L));
        assertTrue(o.esExterior());
    }

    @Test
    public void laVueltaACasaApagaElModoAunqueLaPulseraSigaPerdida() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(true, false, T0);
        o.evaluar(false, false, T0 + OutdoorCore.TAG_LOST_MS);
        assertTrue(o.esExterior());
        assertTrue(o.evaluar(true, false, T0 + OutdoorCore.TAG_LOST_MS + 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void laPulseraRecuperadaApagaElModoAunqueElGpsDigaFuera() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(true, false, T0);
        o.evaluar(false, false, T0 + OutdoorCore.TAG_LOST_MS);
        assertTrue(o.esExterior());
        // GPS clavado fuera al volver: la UWB manda y apaga el modo.
        assertTrue(o.evaluar(false, true, T0 + OutdoorCore.TAG_LOST_MS + 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void sinMuestraGpsNoSeDeclaraNada() {
        OutdoorCore o = new OutdoorCore();
        // GPS apagado desde el principio: jamás exterior.
        assertFalse(o.evaluar(null, false, T0));
        assertFalse(o.evaluar(null, false, T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
        // Con el modo ya activo, perder el GPS lo conserva (histéresis).
        o.evaluar(true, false, T0 + 40 * 60_000L);
        o.evaluar(false, false, T0 + 40 * 60_000L + OutdoorCore.TAG_LOST_MS);
        assertTrue(o.esExterior());
        assertFalse(o.evaluar(null, false, T0 + 41 * 60_000L + OutdoorCore.TAG_LOST_MS));
        assertTrue(o.esExterior());
    }

    @Test
    public void sinZonaHomeConfiguradaLaFuncionEstaApagada() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(null, false, T0);
        assertFalse(o.evaluar(null, false, T0 + 30 * 60_000L));
        assertFalse(o.esExterior());
    }

    @Test
    public void elEstadoPersistidoSobreviveAlReinicio() {
        OutdoorCore o = new OutdoorCore();
        o.evaluar(true, false, T0);
        o.evaluar(false, false, T0 + OutdoorCore.TAG_LOST_MS);
        assertTrue(o.esExterior());

        OutdoorCore r = new OutdoorCore();
        r.restaurar(o.dentroCasa(), o.tagNotOkDesdeMs(), o.esExterior(), o.exteriorDesdeMs());
        assertTrue(r.esExterior());
        assertEquals(o.exteriorDesdeMs(), r.exteriorDesdeMs());
        // Y sigue evaluando bien tras restaurar.
        assertTrue(r.evaluar(true, false, T0 + OutdoorCore.TAG_LOST_MS + 90_000L));
        assertFalse(r.esExterior());
    }

    @Test
    public void restaurarModoCasaIgnoraLaMarcaDeExterior() {
        OutdoorCore r = new OutdoorCore();
        r.restaurar(1, -1, false, T0);
        assertFalse(r.esExterior());
        assertEquals(-1, r.exteriorDesdeMs());
    }
}
