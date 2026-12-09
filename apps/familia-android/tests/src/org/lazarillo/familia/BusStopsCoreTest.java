package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.List;

/** BusStopsCore (mejora F): búsqueda, límite de 4, duplicadas y cuerpo del upsert. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class BusStopsCoreTest {

    @Test
    public void parseaBusquedaYMarcaSimulado() {
        String body = "{\"paradas\":[{\"idparada\":76,\"descripcion\":\"L HUMEDAL\"},"
                + "{\"idparada\":0,\"descripcion\":\"sin id\"}],\"simulado\":true}";
        List<BusStopsCore.Stop> r = BusStopsCore.parseSearch(body);
        assertEquals(1, r.size());          // la fila sin id válido se descarta
        assertEquals(76, r.get(0).idparada);
        assertTrue(BusStopsCore.searchIsSimulated(body));
        assertFalse(BusStopsCore.searchIsSimulated("{\"paradas\":[]}"));
    }

    @Test
    public void respuestaIlegibleDaListaVacia() {
        assertTrue(BusStopsCore.parseSearch("no es json").isEmpty());
        assertTrue(BusStopsCore.parseSaved("").isEmpty());
    }

    @Test
    public void parseaLasGuardadasDeElderBusStops() {
        List<BusStopsCore.Stop> r = BusStopsCore.parseSaved(
                "[{\"idparada\":2,\"descripcion\":\"MUSELÍN\",\"position\":0}]");
        assertEquals(1, r.size());
        assertEquals("MUSELÍN", r.get(0).descripcion);
    }

    @Test
    public void limiteDeCuatroYDuplicadas() {
        List<BusStopsCore.Stop> saved = new ArrayList<>();
        assertNull(BusStopsCore.whyNotAdd(saved, 1));
        for (int i = 1; i <= 4; i++) saved.add(new BusStopsCore.Stop(i, "P" + i));
        assertNotNull(BusStopsCore.whyNotAdd(saved, 5));  // quinta
        assertEquals("Esa parada ya está en la lista.", BusStopsCore.whyNotAdd(saved, 3));
    }

    @Test
    public void cuerpoDelUpsertLlevaMayorParadaYPosicion() throws Exception {
        JSONObject o = new JSONObject(BusStopsCore.upsertBody("carmen",
                new BusStopsCore.Stop(460, "HUMEDAL"), 2));
        assertEquals("carmen", o.getString("elder_id"));
        assertEquals(460, o.getInt("idparada"));
        assertEquals("HUMEDAL", o.getString("descripcion"));
        assertEquals(2, o.getInt("position"));
        assertEquals("paradas", new JSONObject(BusStopsCore.searchBody("  hum ")).getString("action"));
        assertEquals("hum", new JSONObject(BusStopsCore.searchBody("  hum ")).getString("q"));
    }

    @Test
    public void limpiaLaMarcaSimuladaDelNombre() {
        assertEquals("PLAZA DEL HUMEDAL", BusStopsCore.limpio("PLAZA DEL HUMEDAL (SIMULADO)"));
    }
}
