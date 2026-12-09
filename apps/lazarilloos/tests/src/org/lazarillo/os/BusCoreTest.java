package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * BusCore (mejora F): interpretación de la respuesta de la Edge Function
 * emtusa-bus. JSON fijos en el test; la vía real está ensayada aparte (Node
 * contra la API viva, 9 dic 2026) y la integración espera la cuenta EMTUSA.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class BusCoreTest {

    private static final String REAL =
            "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"MUSELÍN\",\"llegadas\":["
            + "{\"linea\":\"6\",\"destino\":\"PORCEYO\",\"minutos\":4,\"actualizado\":\"15:56:06\"},"
            + "{\"linea\":\"1\",\"destino\":\"HOSPITAL\",\"minutos\":0,\"actualizado\":\"15:56:06\"}]}],"
            + "\"simulado\":false}";

    @Test
    public void parseRespuestaReal() throws Exception {
        BusCore.BusSnapshot s = BusCore.parse(REAL, 1000L);
        assertFalse(s.simulado);
        assertEquals(1, s.paradas.size());
        BusCore.BusStopArrivals p = s.paradas.get(0);
        assertEquals(2, p.idparada);
        assertEquals("MUSELÍN", p.descripcion);
        assertEquals(2, p.llegadas.size());
        assertEquals("6", p.llegadas.get(0).linea);
        assertEquals("PORCEYO", p.llegadas.get(0).destino);
        assertEquals(4, p.llegadas.get(0).minutos);
        assertFalse(s.vacio());
    }

    @Test
    public void marcaSimuladoSeConserva() throws Exception {
        String json = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"X\",\"llegadas\":[]}],"
                + "\"simulado\":true}";
        assertTrue(BusCore.parse(json, 0L).simulado);
    }

    @Test
    public void formatoMinutos() {
        assertEquals("AHORA", BusCore.formatMinutos(0));
        assertEquals("1 MIN", BusCore.formatMinutos(1));
        assertEquals("12 MIN", BusCore.formatMinutos(12));
        assertEquals("--", BusCore.formatMinutos(-1));
    }

    @Test
    public void tituloFilaConYSinDestino() {
        assertEquals("6 → PORCEYO",
                BusCore.tituloFila(new BusCore.BusArrivalRow("6", "PORCEYO", 4, "")));
        assertEquals("6", BusCore.tituloFila(new BusCore.BusArrivalRow("6", "", 4, "")));
    }

    @Test
    public void vacioSoloSiNingunaParadaTieneLlegadas() throws Exception {
        String sin = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"A\",\"llegadas\":[]},"
                + "{\"idparada\":3,\"descripcion\":\"B\",\"llegadas\":[]}],\"simulado\":false}";
        assertTrue(BusCore.parse(sin, 0L).vacio());
        String conUna = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"A\",\"llegadas\":["
                + "{\"linea\":\"6\",\"destino\":\"P\",\"minutos\":null,\"actualizado\":null}]}],"
                + "\"simulado\":false}";
        BusCore.BusSnapshot s = BusCore.parse(conUna, 0L);
        assertFalse(s.vacio());
        assertEquals(-1, s.paradas.get(0).llegadas.get(0).minutos); // null de la API → -1
    }

    @Test
    public void edadDelDatoParaElAvisoSinConexion() throws Exception {
        BusCore.BusSnapshot s = BusCore.parse(REAL, 1_000_000L);
        assertEquals(0, BusCore.edadMinutos(s, 1_000_000L));
        assertEquals(5, BusCore.edadMinutos(s, 1_000_000L + 5 * 60_000L));
        assertEquals(0, BusCore.edadMinutos(null, 1_000_000L));
    }

    @Test(expected = org.json.JSONException.class)
    public void jsonQueNoEsDeLaFuncionFalla() throws Exception {
        BusCore.parse("esto no es json", 0L);
    }

    @Test
    public void paradaConErrorEsSinDatosNoVacia() throws Exception {
        String json = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"A\",\"error\":\"sin datos ahora\"},"
                + "{\"idparada\":3,\"descripcion\":\"B\",\"llegadas\":[]}],\"simulado\":false}";
        BusCore.BusSnapshot s = BusCore.parse(json, 0L);
        assertTrue(s.paradas.get(0).sinDatos);
        assertFalse(s.paradas.get(1).sinDatos);
        // una parada sin datos impide decir "no hay buses": no sabemos
        assertFalse(s.vacio());
    }

    @Test
    public void faltaCampoLlegadasTambienEsSinDatos() throws Exception {
        String json = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"A\"}],\"simulado\":false}";
        assertTrue(BusCore.parse(json, 0L).paradas.get(0).sinDatos);
    }

    @Test
    public void listaDeParadasVaciaNoEsNoHayBuses() throws Exception {
        BusCore.BusSnapshot s = BusCore.parse("{\"paradas\":[],\"simulado\":false}", 0L);
        assertFalse(s.vacio()); // antes se pintaba "No hay buses previstos"
        assertTrue(BusCore.sinParadas(s));
        assertFalse(BusCore.sinParadas(BusCore.parse(REAL, 0L)));
        assertFalse(BusCore.sinParadas(null));
        // sin la clave "paradas" también es "no sé"
        assertTrue(BusCore.sinParadas(BusCore.parse("{\"simulado\":false}", 0L)));
    }

    @Test
    public void todasSinDatosQuitaLaHora() throws Exception {
        String json = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"A\",\"error\":\"x\"},"
                + "{\"idparada\":3,\"descripcion\":\"B\"}],\"simulado\":false}";
        assertTrue(BusCore.todasSinDatos(BusCore.parse(json, 0L)));
        String mixto = "{\"paradas\":[{\"idparada\":2,\"descripcion\":\"A\",\"error\":\"x\"},"
                + "{\"idparada\":3,\"descripcion\":\"B\",\"llegadas\":[]}],\"simulado\":false}";
        assertFalse(BusCore.todasSinDatos(BusCore.parse(mixto, 0L)));
        assertFalse(BusCore.todasSinDatos(BusCore.parse("{\"paradas\":[]}", 0L)));
        assertFalse(BusCore.todasSinDatos(null));
    }

    @Test
    public void topeDeEdadDeLosMinutosSinRed() throws Exception {
        BusCore.BusSnapshot s = BusCore.parse(REAL, 1_000_000L);
        assertFalse(BusCore.caducado(s, 1_000_000L));
        assertFalse(BusCore.caducado(s, 1_000_000L + 10 * 60_000L)); // 10 min: aún vale
        assertTrue(BusCore.caducado(s, 1_000_000L + 11 * 60_000L));  // 11 min: no se enseñan
        assertTrue(BusCore.caducado(null, 0L));
    }
}
