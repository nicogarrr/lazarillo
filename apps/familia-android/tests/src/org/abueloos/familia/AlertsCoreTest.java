package org.abueloos.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.List;

/** Avisos del AlertEngine: parseo, severidad y fecha corta. Sin red.
 *  Robolectric por el org.json real (el android.jar del host es stub). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AlertsCoreTest {

    private static JSONObject row(String nivel, String accion, String texto, String occurred) throws Exception {
        JSONObject o = new JSONObject();
        o.put("elder_id", "carmen-a1b2c3");
        o.put("alerta_id", "A-0007");
        o.put("nivel", nivel);
        o.put("accion", accion);
        o.put("texto", texto);
        o.put("occurred_at", occurred);
        return o;
    }

    @Test
    public void parseaFilasYConservaMarcaSimulado() throws Exception {
        JSONArray rows = new JSONArray();
        rows.put(row("VIGILANCIA", "abrir",
                "[Lazarillo SIMULADO] VIGILANCIA: el escudo anti-estafa bloqueó un SMS. — SIMULADO",
                "2026-12-09T12:30:00+00:00"));
        List<AlertsCore.AlertMsg> out = AlertsCore.parse(rows);
        assertEquals(1, out.size());
        assertEquals("carmen-a1b2c3", out.get(0).elderId);
        assertEquals("A-0007", out.get(0).alertaId);
        assertEquals("VIGILANCIA", out.get(0).nivel);
        assertTrue(out.get(0).texto.contains("[Lazarillo SIMULADO]"));
    }

    @Test
    public void filasRotasSeSaltanYNullVale() throws Exception {
        assertEquals(0, AlertsCore.parse(null).size());
        JSONArray rows = new JSONArray();
        rows.put(row("INFO", "abrir", "", "2026-12-09T10:00:00+00:00")); // sin texto: fuera
        rows.put("no-es-un-objeto");
        rows.put(row("AVISO", "escalar", "sigue sin acuse", "2026-12-09T11:00:00+00:00"));
        List<AlertsCore.AlertMsg> out = AlertsCore.parse(rows);
        assertEquals(1, out.size());
        assertEquals("AVISO", out.get(0).nivel);
    }

    @Test
    public void nivelRankOrdenaSeveridad() {
        assertTrue(AlertsCore.nivelRank("CRITICO") > AlertsCore.nivelRank("AVISO"));
        assertTrue(AlertsCore.nivelRank("AVISO") > AlertsCore.nivelRank("VIGILANCIA"));
        assertTrue(AlertsCore.nivelRank("VIGILANCIA") > AlertsCore.nivelRank("INFO"));
        assertEquals(0, AlertsCore.nivelRank("inventado")); // desconocido: suave
    }

    @Test
    public void fechaCortaEnHoraLocalNoUTC() {
        java.util.TimeZone madrid = java.util.TimeZone.getTimeZone("Europe/Madrid");
        java.util.TimeZone utc = java.util.TimeZone.getTimeZone("UTC");
        // Diciembre: Madrid = UTC+1. La hora mostrada es la de quien lo lee.
        assertEquals("9 dic 13:30", AlertsCore.fechaCorta("2026-12-09T12:30:00+00:00", madrid));
        assertEquals("9 dic 12:30", AlertsCore.fechaCorta("2026-12-09T12:30:00+00:00", utc));
        // Fracción de segundo de Postgres: no rompe el parseo.
        assertEquals("1 ene 09:05", AlertsCore.fechaCorta("2027-01-01T08:05:11.123456+00:00", madrid));
        // Con offset distinto de Z: se respeta el instante real.
        assertEquals("9 dic 13:30", AlertsCore.fechaCorta("2026-12-09T13:30:00+01:00", madrid));
        assertEquals("", AlertsCore.fechaCorta(""));
        assertEquals("", AlertsCore.fechaCorta(null));
        assertEquals("", AlertsCore.fechaCorta("corta"));
        assertEquals("", AlertsCore.fechaCorta("2026-13-45T99:99:99+00:00"));
    }
}
