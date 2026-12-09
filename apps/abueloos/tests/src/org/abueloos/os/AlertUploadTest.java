package org.abueloos.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.abueloos.os.alerts.AlertCenter;
import org.abueloos.os.alerts.AlertEngine;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Subida del log del AlertEngine a elder_alert_messages (migración 006):
 * drena la cola local simulada con HTTP inyectado (falso), sin red ni
 * Supabase real. El offset persistido evita duplicados entre syncs.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AlertUploadTest {

    private Context c;
    private FakeHttp http;

    private static final class Call {
        final String url, body;
        Call(String url, String body) { this.url = url; this.body = body; }
    }

    /** HTTP guionizado: responde OK o null (fallo) por llamada, en orden. */
    private static final class FakeHttp implements FamilySyncClient.Http {
        final List<Call> calls = new ArrayList<>();
        final List<Boolean> script = new ArrayList<>();  // true = 2xx, false = fallo
        FakeHttp respond(boolean ok) { script.add(ok); return this; }
        @Override public String json(String url, String method, String apiKey,
                                     String jsonBody, String prefer) {
            calls.add(new Call(url, jsonBody));
            boolean ok = script.isEmpty() || script.remove(0);
            return ok ? "[]" : null;
        }
    }

    @Before public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        http = new FakeHttp();
        FamilySyncClient.setHttpHookForTests(http);
        AlertCenter.resetForTests();
        AbueloStore.setSupabaseConfig(c, "https://proyecto.supabase.co", "anon-simulada");
        AbueloStore.setElderId(c, "carmen");
        AbueloStore.setAlertUploadOffset(c, 0);
    }

    @After public void tearDown() {
        FamilySyncClient.setHttpHookForTests(null);
        AlertCenter.resetForTests();
    }

    private static AlertEngine.Message msg(String alertaId, String accion, long t, String... dest) {
        AlertEngine.Message m = new AlertEngine.Message();
        m.alertaId = alertaId;
        m.nivel = AlertEngine.AVISO;
        m.accion = accion;
        m.destinatarios = Arrays.asList(dest);
        m.texto = AlertEngine.MARCA + " Carmen necesita ayuda en la cocina. " + AlertEngine.ETIQUETA;
        m.t = t;
        m.certeza = "OBSERVADO";
        m.prioridadCsi = "SIN_CSI";
        m.fall = "OBSERVADO";
        return m;
    }

    @Test
    public void subeLosMensajesNuevosYAvanzaElOffset() {
        AlertCenter.outbox(c).enqueue(msg("A-0001", "abrir", 1_733_700_000L, "pantalla-mayor"));
        AlertCenter.outbox(c).enqueue(msg("A-0001", "escalar", 1_733_700_030L, "familia-1", "familia-2"));

        int sent = FamilySyncClient.uploadAlertMessages(c);

        assertEquals(2, sent);
        assertEquals(2, http.calls.size());
        Call first = http.calls.get(0);
        assertTrue(first.url.contains("/rest/v1/elder_alert_messages"));
        assertTrue(first.url.contains("on_conflict=elder_id,alerta_id,accion,occurred_at"));
        try {
            JSONObject body = new JSONObject(first.body);
            assertEquals("carmen", body.getString("elder_id"));
            assertEquals("A-0001", body.getString("alerta_id"));
            assertEquals("abrir", body.getString("accion"));
            assertEquals("OBSERVADO", body.getString("fall"));
            assertTrue(body.getString("texto").startsWith(AlertEngine.MARCA));
            JSONArray dest = body.getJSONArray("destinatarios");
            assertEquals("pantalla-mayor", dest.getString(0));
            assertTrue(body.getString("occurred_at").startsWith("2024-"));  // epoch real, no relativo
        } catch (Exception e) {
            throw new AssertionError(e);
        }
        assertEquals(2, AbueloStore.alertUploadOffset(c));
    }

    @Test
    public void segundoSyncSoloSubeLoNuevo() {
        AlertCenter.outbox(c).enqueue(msg("A-0001", "abrir", 1_733_700_000L, "pantalla-mayor"));
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(1, http.calls.size());

        AlertCenter.outbox(c).enqueue(msg("A-0001", "escalar", 1_733_700_030L, "familia-1"));
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(2, http.calls.size());
        assertTrue(http.calls.get(1).body.contains("\"accion\":\"escalar\""));
    }

    @Test
    public void falloHttpMantieneOffsetParaReintentar() {
        AlertCenter.outbox(c).enqueue(msg("A-0001", "abrir", 1_733_700_000L, "pantalla-mayor"));
        AlertCenter.outbox(c).enqueue(msg("A-0001", "escalar", 1_733_700_030L, "familia-1"));
        http.respond(true).respond(false);  // el primero entra, el segundo cae

        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(1, AbueloStore.alertUploadOffset(c));

        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));  // reintento ya sin fallos
        assertEquals(2, AbueloStore.alertUploadOffset(c));
        assertTrue(http.calls.get(2).body.contains("\"accion\":\"escalar\""));
    }

    @Test
    public void sinNubeConfiguradaNoLlamaANadie() {
        AbueloStore.setSupabaseConfig(c, "", "");
        AlertCenter.outbox(c).enqueue(msg("A-0001", "abrir", 1_733_700_000L, "pantalla-mayor"));
        assertEquals(0, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(0, http.calls.size());
    }

    @Test
    public void offsetMayorQueLaColaSeReinicia() {
        // Tras reinicio del proceso la cola en memoria empieza vacía pero el
        // offset persiste: sin corrección no se subiría nada nunca más.
        AbueloStore.setAlertUploadOffset(c, 7);
        AlertCenter.outbox(c).enqueue(msg("A-0009", "abrir", 1_733_700_000L, "pantalla-mayor"));
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(1, AbueloStore.alertUploadOffset(c));
        assertTrue(http.calls.get(0).body.contains("A-0009"));
    }
}
