package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.lazarillo.os.FenceCore.Evento;
import org.lazarillo.os.FenceCore.Transicion;
import org.lazarillo.os.FenceCore.Zona;
import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Fence del móvil (B, 9 dic 2026): dentro/fuera con histéresis por zona.
 * Interino sin flag por zona (eso es la 011 de Nico): toda zona declara.
 */
public class FenceCoreTest {

    private static Zona z(String nombre, float distancia, float radio) {
        return new Zona(nombre, distancia, radio);
    }

    @Test
    public void entrarEnUnaZonaDeclaraEntrada() {
        FenceCore f = new FenceCore();
        assertTrue(f.muestra(Collections.singletonList(z("casa", 500f, 100f))).isEmpty());
        List<Transicion> t = f.muestra(Collections.singletonList(z("casa", 50f, 100f)));
        assertEquals(1, t.size());
        assertEquals(Evento.ENTRADA, t.get(0).evento);
        assertEquals("casa", t.get(0).zona);
        assertTrue(f.estaDentro("casa"));
    }

    @Test
    public void salirDeclaraSoloPasadaLaBandaMuerta() {
        FenceCore f = new FenceCore();
        f.muestra(Collections.singletonList(z("casa", 50f, 100f)));
        // En el borde (radio + 30 m < radio + 40 m): sigue dentro, sin salida.
        assertTrue(f.muestra(Collections.singletonList(z("casa", 130f, 100f))).isEmpty());
        assertTrue(f.estaDentro("casa"));
        // Radio + 41 m: fuera, declara SALIDA una sola vez.
        List<Transicion> t = f.muestra(Collections.singletonList(z("casa", 141f, 100f)));
        assertEquals(1, t.size());
        assertEquals(Evento.SALIDA, t.get(0).evento);
        assertFalse(f.estaDentro("casa"));
        assertTrue(f.muestra(Collections.singletonList(z("casa", 500f, 100f))).isEmpty());
    }

    @Test
    public void laBandaMuertaNoGeneraFantasmaAlVolver() {
        FenceCore f = new FenceCore();
        f.muestra(Collections.singletonList(z("casa", 50f, 100f)));
        f.muestra(Collections.singletonList(z("casa", 141f, 100f))); // SALIDA
        // De vuelta en el borde: fuera aún (histéresis), sin ENTRADA fantasma.
        assertTrue(f.muestra(Collections.singletonList(z("casa", 130f, 100f))).isEmpty());
        assertFalse(f.estaDentro("casa"));
        List<Transicion> t = f.muestra(Collections.singletonList(z("casa", 99f, 100f)));
        assertEquals(1, t.size());
        assertEquals(Evento.ENTRADA, t.get(0).evento);
    }

    @Test
    public void variasZonasSonIndependientes() {
        FenceCore f = new FenceCore();
        List<Transicion> t = f.muestra(Arrays.asList(z("casa", 50f, 100f), z("iglesia", 20f, 60f)));
        assertEquals(2, t.size());
        assertTrue(f.estaDentro("casa"));
        assertTrue(f.estaDentro("iglesia"));
        t = f.muestra(Arrays.asList(z("casa", 500f, 100f), z("iglesia", 20f, 60f)));
        assertEquals(1, t.size());
        assertEquals("casa", t.get(0).zona);
        assertEquals(Evento.SALIDA, t.get(0).evento);
        assertTrue(f.estaDentro("iglesia"));
    }

    @Test
    public void unaZonaQueDesapareceNoDeclaraFantasma() {
        FenceCore f = new FenceCore();
        f.muestra(Collections.singletonList(z("casa", 50f, 100f)));
        // La familia borra la zona: la muestra vacía no declara nada.
        assertTrue(f.muestra(Collections.<Zona>emptyList()).isEmpty());
        assertTrue(f.estaDentro("casa"));
        // Muestras nulas o zonas malas tampoco.
        assertTrue(f.muestra(null).isEmpty());
        assertTrue(f.muestra(Collections.singletonList(z("", 0f, 100f))).isEmpty());
    }
}
