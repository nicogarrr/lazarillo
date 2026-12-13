package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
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
    public void parseaAcuseYResolucion() throws Exception {
        JSONArray rows = new JSONArray();
        JSONObject acusado = row("AVISO", "escalar", "sigue sin acuse",
                "2026-12-09T11:00:00+00:00");
        acusado.put("id", 42);
        acusado.put("acknowledged_at", "2026-12-09T11:05:00+00:00");
        acusado.put("acknowledged_by", "user-1");
        acusado.put("resolved_at", JSONObject.NULL);
        rows.put(acusado);
        JSONObject resuelto = row("CRITICO", "resolver", "SOS atendido",
                "2026-12-09T10:00:00+00:00");
        resuelto.put("id", 43);
        resuelto.put("acknowledged_at", "2026-12-09T10:01:00+00:00");
        resuelto.put("acknowledged_by", "user-1");
        resuelto.put("resolved_at", "2026-12-09T10:04:00+00:00");
        resuelto.put("resolved_by", "user-2");
        rows.put(resuelto);
        JSONObject pendiente = row("INFO", "abrir", "sin tocar",
                "2026-12-09T09:00:00+00:00");
        pendiente.put("id", 44);
        rows.put(pendiente);

        List<AlertsCore.AlertMsg> out = AlertsCore.parse(rows);
        assertEquals(3, out.size());
        assertEquals(42, out.get(0).messageId);
        assertTrue(out.get(0).acknowledged());
        assertFalse(out.get(0).resolved());
        assertFalse(out.get(0).pendingAck());
        assertEquals("", out.get(0).resolvedAt);
        assertTrue(out.get(1).resolved());
        assertEquals("user-2", out.get(1).resolvedBy);
        assertTrue(out.get(2).pendingAck());

        java.util.TimeZone utc = java.util.TimeZone.getTimeZone("UTC");
        assertEquals("Atendido por ti · 9 dic 11:05",
                AlertsCore.estadoTexto(out.get(0), "user-1", utc));
        assertEquals("Atendido por un familiar · 9 dic 11:05",
                AlertsCore.estadoTexto(out.get(0), "otro", utc));
        assertEquals("Resuelto · 9 dic 10:04",
                AlertsCore.estadoTexto(out.get(1), "user-1", utc));
        assertEquals("", AlertsCore.estadoTexto(out.get(2), "user-1", utc));
    }

    @Test
    public void ackBodyLlevaIdYResolve() throws Exception {
        JSONObject o = new JSONObject(AlertsCore.ackBody(42, true));
        assertEquals(42, o.getLong("p_message_id"));
        assertTrue(o.getBoolean("p_resolve"));
        assertFalse(new JSONObject(AlertsCore.ackBody(7, false)).getBoolean("p_resolve"));
    }

    @Test
    public void sinIdNoSePuedeAcusar() throws Exception {
        JSONArray rows = new JSONArray();
        rows.put(row("INFO", "abrir", "sin id", "2026-12-09T09:00:00+00:00"));
        List<AlertsCore.AlertMsg> out = AlertsCore.parse(rows);
        assertEquals(0, out.get(0).messageId);
        assertFalse(out.get(0).pendingAck());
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

    @Test
    public void confirmBodyLlevaMensajeYTipo() throws Exception {
        JSONObject o = new JSONObject(AlertsCore.confirmBody(42L, "voy"));
        assertEquals(42L, o.getLong("p_message_id"));
        assertEquals("voy", o.getString("p_kind"));
        JSONObject nulo = new JSONObject(AlertsCore.confirmBody(7L, null));
        assertEquals("", nulo.getString("p_kind"));
    }
}
