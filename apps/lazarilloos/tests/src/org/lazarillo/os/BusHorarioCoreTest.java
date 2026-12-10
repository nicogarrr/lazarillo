package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.nio.file.Files;
import java.nio.file.Paths;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * BusHorarioCore (mejora F-GTFS): próximos buses SEGÚN HORARIO oficial EMTUSA.
 * Fixture sintético pequeño montado para el test (marcado aquí mismo); el
 * extracto real del GTFS del NAP se ensayó aparte con la misma clase
 * (10 dic 2026: día normal, domingo, festivos 6/7/24/25 dic, búhos pasada
 * medianoche, cambio de día, fin de vigencia y parada inexistente).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class BusHorarioCoreTest {

    /**
     * FIXTURE SINTÉTICO (no es dato real): parada "140" con línea 4 a las 8:00
     * y 8:15 de lunes a viernes y búho B4 a 25:10 los viernes; servicio festivo
     * con viajes el 6 dic; servicio especial SIN viajes el 25 dic.
     */
    private static final String FIXTURE = "{"
            + "\"fuente\":\"FIXTURE DE TEST\","
            + "\"desde\":20261130,\"hasta\":20270103,"
            + "\"servicios\":{"
            + "  \"lv\":{\"dias\":[1,1,1,1,1,0,0],\"ini\":20261130,\"fin\":20270103,\"mas\":[],\"menos\":[20261225],\"viajes\":100},"
            + "  \"fest\":{\"dias\":[0,0,0,0,0,0,0],\"ini\":20261130,\"fin\":20270103,\"mas\":[20261206],\"menos\":[],\"viajes\":50},"
            + "  \"esp\":{\"dias\":[0,0,0,0,0,0,0],\"ini\":20261130,\"fin\":20270103,\"mas\":[20261225],\"menos\":[],\"viajes\":0}"
            + "},"
            + "\"paradas\":{"
            + "  \"140\":{\"nombre\":\"INSTITUTO\",\"lineas\":["
            + "    {\"linea\":\"4\",\"destino\":\"VIESQUES\",\"servicio\":\"lv\",\"min\":[480,495]},"
            + "    {\"linea\":\"4\",\"destino\":\"VIESQUES\",\"servicio\":\"fest\",\"min\":[600]},"
            + "    {\"linea\":\"B4\",\"destino\":\"VEGA\",\"servicio\":\"lv\",\"min\":[1510]}"
            + "  ]}"
            + "}}";

    /**
     * FIXTURE SINTÉCTICO para el fin de vigencia: servicio diario con línea 4
     * a las 8:00 y búho B4 a 25:00 (1:00 del día siguiente); vigencia
     * 1-20 dic 2026. La noche del 20 al 21 el único arrastre real es el B4.
     */
    private static final String FIXTURE_FIN = "{"
            + "\"fuente\":\"FIXTURE DE TEST\","
            + "\"desde\":20261201,\"hasta\":20261220,"
            + "\"servicios\":{"
            + "  \"diario\":{\"dias\":[1,1,1,1,1,1,1],\"ini\":20261201,\"fin\":20261220,\"mas\":[],\"menos\":[],\"viajes\":10}"
            + "},"
            + "\"paradas\":{"
            + "  \"140\":{\"nombre\":\"INSTITUTO\",\"lineas\":["
            + "    {\"linea\":\"4\",\"destino\":\"VIESQUES\",\"servicio\":\"diario\",\"min\":[480]},"
            + "    {\"linea\":\"B4\",\"destino\":\"VEGA\",\"servicio\":\"diario\",\"min\":[1500]}"
            + "  ]}"
            + "}}";

    private BusHorarioCore.Horario horario() throws Exception {
        return BusHorarioCore.cargar(FIXTURE);
    }

    @Test
    public void diaDeSemanaConocido() {
        // 10 dic 2026 es jueves; 6 dic 2026 domingo; 25 dic 2026 viernes.
        assertEquals(3, BusHorarioCore.diaDeSemana(20261210));
        assertEquals(6, BusHorarioCore.diaDeSemana(20261206));
        assertEquals(4, BusHorarioCore.diaDeSemana(20261225));
    }

    @Test
    public void sumaDiasCruzaMesYAno() {
        assertEquals(20261201, BusHorarioCore.sumaDias(20261130, 1));
        assertEquals(20270101, BusHorarioCore.sumaDias(20261231, 1));
        assertEquals(20261130, BusHorarioCore.sumaDias(20261201, -1));
    }

    @Test
    public void diaNormalDaLosProximos() throws Exception {
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261210, 475, 3);
        assertEquals(BusHorarioCore.Estado.OK, r.estado);
        assertEquals(3, r.llegadas.size()); // los dos de la 4 y el búho de esta noche
        assertEquals("4", r.llegadas.get(0).linea);
        assertEquals("8:00", r.llegadas.get(0).hora);
        assertEquals(5, r.llegadas.get(0).minPara);
        assertFalse(r.llegadas.get(0).manana);
        assertEquals("B4", r.llegadas.get(2).linea);
        assertTrue(r.llegadas.get(2).manana);
        assertTrue(r.aviso.contains("30 nov"));
        assertTrue(r.aviso.contains("3 ene"));
    }

    @Test
    public void festivoConViajesUsaServicioEspecial() throws Exception {
        // 6 dic 2026 (domingo): solo activa el festivo por excepción tipo 1.
        // La ventana de 26h también enseña los primeros de mañana (lunes L-V).
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261206, 500, 3);
        assertEquals(BusHorarioCore.Estado.OK, r.estado);
        assertEquals(3, r.llegadas.size());
        assertEquals("10:00", r.llegadas.get(0).hora);
        assertFalse(r.llegadas.get(0).manana);
        assertTrue(r.llegadas.get(1).manana);
        assertEquals("8:00", r.llegadas.get(1).hora);
    }

    @Test
    public void festivoSinViajesNoAfirmaQueNoHayBuses() throws Exception {
        // 25 dic: el L-V está quitado (tipo 2) y el especial activo no tiene viajes.
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261225, 600, 3);
        assertEquals(BusHorarioCore.Estado.SIN_HORARIO_PUBLICADO, r.estado);
        assertTrue(r.llegadas.isEmpty());
        assertTrue(r.aviso.contains("no tiene horario publicado"));
    }

    @Test
    public void buhoPasadaMedianoche() throws Exception {
        // Viernes 23:55: el búho de 25:10 del viernes pasa a la 1:10, en 75 min.
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261211, 1435, 3);
        assertEquals(BusHorarioCore.Estado.OK, r.estado);
        assertEquals("B4", r.llegadas.get(0).linea);
        assertEquals("1:10", r.llegadas.get(0).hora);
        assertEquals(75, r.llegadas.get(0).minPara);
        assertTrue(r.llegadas.get(0).manana);
    }

    @Test
    public void buhoVistoDesdeLaMadrugadaDelDiaSiguiente() throws Exception {
        // Sábado 1:05: el mismo búho (día de servicio viernes) llega en 5 min.
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261212, 65, 3);
        assertEquals(BusHorarioCore.Estado.OK, r.estado);
        assertEquals("B4", r.llegadas.get(0).linea);
        assertEquals(5, r.llegadas.get(0).minPara);
    }

    @Test
    public void domingoSinServicio() throws Exception {
        // 13 dic 2026 domingo: ni L-V ni festivos activos, y no es día sin horario.
        // Aun así la tarjeta ofrece el primer bus de mañana (lunes), marcado.
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261213, 600, 3);
        assertEquals(BusHorarioCore.Estado.SIN_SERVICIO_HOY, r.estado);
        assertFalse(r.llegadas.isEmpty());
        assertTrue(r.llegadas.get(0).manana);
        assertEquals("8:00", r.llegadas.get(0).hora);
    }

    @Test
    public void sinMasHoyOfreceManana() throws Exception {
        // Jueves a las 8:16: ya pasaron los dos buses de la línea 4.
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20261210, 496, 3);
        assertEquals(BusHorarioCore.Estado.SIN_MAS_HOY, r.estado);
        assertFalse(r.llegadas.isEmpty());
        assertTrue(r.llegadas.get(0).manana);
        assertEquals("B4", r.llegadas.get(0).linea); // el búho de esta noche es lo primero
        assertEquals("1:10", r.llegadas.get(0).hora);
    }

    @Test
    public void diaDespuesDelFinSoloMuestraArrastresReales() throws Exception {
        // 21 dic 00:30: el feed acabó el 20; lo único mostrable es el búho de
        // la víspera (25:00 del día 20 = 1:00 del 21), un arrastre real.
        BusHorarioCore.Horario h = BusHorarioCore.cargar(FIXTURE_FIN);
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(h, "140", 20261221, 30, 5);
        assertEquals(BusHorarioCore.Estado.OK, r.estado);
        assertEquals(1, r.llegadas.size());
        assertEquals("B4", r.llegadas.get(0).linea);
        assertEquals("1:00", r.llegadas.get(0).hora);
        assertEquals(30, r.llegadas.get(0).minPara);
    }

    @Test
    public void pasadoElUltimoArrastreEsHorarioNoVigente() throws Exception {
        // 21 dic 08:00: el último arrastre de la víspera ya pasó. No es
        // "ausencia de servicio": es que el horario ya no cubre.
        BusHorarioCore.Horario h = BusHorarioCore.cargar(FIXTURE_FIN);
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(h, "140", 20261221, 480, 5);
        assertEquals(BusHorarioCore.Estado.FUERA_DE_VIGENCIA, r.estado);
        assertTrue(r.llegadas.isEmpty());
        assertTrue(r.aviso.contains("no está incluido"));
    }

    @Test
    public void fueraDeVigenciaLoDice() throws Exception {
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "140", 20270110, 600, 3);
        assertEquals(BusHorarioCore.Estado.FUERA_DE_VIGENCIA, r.estado);
        assertTrue(r.llegadas.isEmpty());
        assertTrue(r.aviso.contains("no está incluido"));
    }

    @Test
    public void paradaDesconocidaEsNoSe() throws Exception {
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(horario(), "9999", 20261210, 600, 3);
        assertEquals(BusHorarioCore.Estado.SIN_PARADA, r.estado);
    }

    @Test
    public void formatos() {
        assertEquals("7:05", BusHorarioCore.horaTexto(425));
        assertEquals("0:01", BusHorarioCore.horaTexto(1441));
        assertEquals("AHORA", BusHorarioCore.formatMinutos(0));
        assertEquals("1 MIN", BusHorarioCore.formatMinutos(1));
        assertEquals("4 MIN", BusHorarioCore.formatMinutos(4));
        assertEquals("--", BusHorarioCore.formatMinutos(-1));
        assertEquals("30 nov", BusHorarioCore.fechaCorta(20261130));
        assertEquals("3 ene", BusHorarioCore.fechaCorta(20270103));
    }

    @Test
    public void etiquetaDiaUsaFechasCiviles() {
        int hoy = 20261210;
        org.junit.Assert.assertEquals("", BusHorarioCore.etiquetaDia(20261210, hoy));
        org.junit.Assert.assertEquals("mañana", BusHorarioCore.etiquetaDia(20261211, hoy));
        org.junit.Assert.assertEquals("pasado mañana", BusHorarioCore.etiquetaDia(20261212, hoy));
        org.junit.Assert.assertEquals(BusHorarioCore.fechaCorta(20261213),
                BusHorarioCore.etiquetaDia(20261213, hoy));
        // cambio de mes y de año
        org.junit.Assert.assertEquals("mañana", BusHorarioCore.etiquetaDia(20270101, 20261231));
        org.junit.Assert.assertEquals("pasado mañana", BusHorarioCore.etiquetaDia(20270101, 20261230));
    }

    @Test
    public void fechaDesdeDiasEsInversaDeDiasDesdeEpoch() {
        int[] fechas = {20261210, 20270103, 20260228, 20240301, 19700101};
        for (int f : fechas) {
            org.junit.Assert.assertEquals(f,
                    BusHorarioCore.fechaDesdeDias(BusHorarioCore.diasDesdeEpoch(f)));
        }
    }

    @Test
    public void parada623el10aLas2350EsPasadoManana() throws Exception {
        // Regresión con el extracto REAL: parada 623 (RESIDENCIA EL CARMEN),
        // 10 dic 2026 23:50. La primera salida es el B3 de día de servicio 11
        // a las 24:49 -> 12 dic 0:09 civil: PASADO mañana, no "mañana".
        String json = new String(Files.readAllBytes(
                Paths.get("../res/raw/bus_horario.json")), java.nio.charset.StandardCharsets.UTF_8);
        BusHorarioCore.Horario h = BusHorarioCore.cargar(json);
        BusHorarioCore.Resultado r = BusHorarioCore.proximas(h, "623", 20261210, 1430, 3);
        // Ese jueves no para ningún bus en la 623 según el feed: la tarjeta
        // lo dice y ofrece la primera salida, que es de PASADO mañana.
        org.junit.Assert.assertEquals(BusHorarioCore.Estado.SIN_SERVICIO_HOY, r.estado);
        org.junit.Assert.assertFalse(r.llegadas.isEmpty());
        BusHorarioCore.Llegada p = r.llegadas.get(0);
        org.junit.Assert.assertEquals("B3", p.linea);
        org.junit.Assert.assertEquals("MONTEVIL", p.destino);
        org.junit.Assert.assertEquals("0:09", p.hora);
        org.junit.Assert.assertEquals(20261212, p.fechaCivil);
        // El booleano antiguo no basta para nombrar el día:
        org.junit.Assert.assertTrue(p.manana);
        org.junit.Assert.assertEquals("pasado mañana",
                BusHorarioCore.etiquetaDia(p.fechaCivil, 20261210));
    }
}