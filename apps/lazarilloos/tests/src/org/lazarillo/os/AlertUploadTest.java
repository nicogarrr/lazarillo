package org.lazarillo.os;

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

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;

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
        LazarilloStore.setSupabaseConfig(c, "https://proyecto.supabase.co", "anon-simulada");
        LazarilloStore.setElderId(c, "carmen");
        LazarilloStore.setAlertUploadOffset(c, 0);
        LazarilloStore.setAlertEngineState(c, "");
        LazarilloStore.setAlertOutboxState(c, "");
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
        assertEquals(2, LazarilloStore.alertUploadOffset(c));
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
        assertEquals(1, LazarilloStore.alertUploadOffset(c));

        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));  // reintento ya sin fallos
        assertEquals(2, LazarilloStore.alertUploadOffset(c));
        assertTrue(http.calls.get(2).body.contains("\"accion\":\"escalar\""));
    }

    @Test
    public void sinNubeConfiguradaNoLlamaANadie() {
        LazarilloStore.setSupabaseConfig(c, "", "");
        AlertCenter.outbox(c).enqueue(msg("A-0001", "abrir", 1_733_700_000L, "pantalla-mayor"));
        assertEquals(0, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(0, http.calls.size());
    }

    @Test
    public void reinicioNoPierdeLosPendientesDeSubir() {
        // A4-integridad (auditor): la cola era solo memoria; un reinicio del
        // móvil perdía para siempre lo encolado y no aceptado aún por la nube.
        AlertCenter.outbox(c).enqueue(msg("A-0001", "abrir", 1_733_700_000L, "pantalla-mayor"));
        AlertCenter.outbox(c).enqueue(msg("A-0001", "escalar", 1_733_700_030L, "familia-1", "familia-2"));
        http.respond(true).respond(false);   // entra el primero, cae el segundo
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));

        AlertCenter.guardar(c);              // lo hace el servicio en cada tick
        AlertCenter.resetForTests();         // reinicio del proceso

        // El pendiente vuelve con texto y destinatarios intactos y el
        // siguiente sync sube SOLO ese: ni pérdida ni duplicado.
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
        assertTrue(http.calls.get(2).body.contains("\"accion\":\"escalar\""));
        assertTrue(http.calls.get(2).body.contains("familia-2"));
        assertEquals(1, AlertCenter.outbox(c).messages.size());
        assertEquals(AlertEngine.AVISO, AlertCenter.outbox(c).messages.get(0).nivel);
    }

    @Test
    public void mensajeConTextoVacioSobreviveAlReinicio() {
        // A4 v2 (auditor): un mensaje con texto "" se exportaba como campo
        // vacío y dec("") lo devolvía null: se DESCARTABA al restaurar. La
        // cola en memoria lo acepta; la restauración debe ser igual de
        // permisiva.
        AlertEngine.Message m = msg("A-0009", "abrir", 1_733_700_000L, "familia-1");
        m.texto = "";
        AlertCenter.outbox(c).enqueue(m);
        AlertCenter.guardar(c);
        AlertCenter.resetForTests();

        assertEquals(1, AlertCenter.outbox(c).messages.size());
        assertEquals("", AlertCenter.outbox(c).messages.get(0).texto);
        http.respond(true);
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
    }

    @Test
    public void offsetViejoSinColaGuardadaVuelveACero() {
        // A4 v2 (auditor, medido): un móvil que actualiza desde una versión
        // sin cola persistida arranca con cola vacía y offset k > 0: los k
        // primeros avisos nuevos no se subirían nunca. El offset se reinicia
        // a 0 al crear el motor siempre que la cola arranca vacía.
        LazarilloStore.setAlertUploadOffset(c, 3);
        LazarilloStore.setAlertOutboxState(c, "");
        AlertCenter.resetForTests();

        AlertCenter.outbox(c);   // crea el motor (y restaura)
        assertEquals(0, LazarilloStore.alertUploadOffset(c));
        AlertCenter.outbox(c).enqueue(msg("A-0010", "abrir", 1_733_700_000L, "familia-1"));
        http.respond(true);
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
    }

    @Test
    public void sufijoPersistidoEstaAcotado() {
        // A4 v2 (auditor): con la nube caída el sufijo crecía sin límite y
        // se reescribía entero cada segundo con el SOS abierto. Se persisten
        // como máximo 500, los MÁS NUEVOS.
        for (int i = 0; i < 510; i++) {
            AlertCenter.outbox(c).enqueue(
                    msg("A-" + (1000 + i), "abrir", 1_733_700_000L + i, "familia-1"));
        }
        AlertCenter.guardar(c);
        String estado = LazarilloStore.alertOutboxState(c);
        int lineas = 0;
        for (String l : estado.split("\n")) {
            if (l.startsWith("msg\t")) lineas++;
        }
        assertEquals(500, lineas);
        assertTrue("se conserva el más nuevo", estado.contains("A-1509"));
        assertTrue("se descarta el más antiguo", !estado.contains("A-1000\t"));

        // Y al restaurar no falta el más nuevo.
        AlertCenter.resetForTests();
        assertEquals(500, AlertCenter.outbox(c).messages.size());
    }

    @Test
    public void escapeRotoEnElTextoNoBloqueaLaCola() {
        // C3d (auditor): un texto con escape roto (%ZZ) daba dec()=null, se
        // encolaba con texto null, el POST fallaba (columna not null) y
        // bloqueaba la cola entera hasta el reinicio. Ahora se descarta ese
        // mensaje y el resto de la cola sigue.
        LazarilloStore.setAlertOutboxState(c,
                "LZOUT1\n"
                + "msg\tA-0001\tAVISO\tabrir\tfamilia-1\ttexto+bueno\t1733700000\tOBSERVADO\tSIN_CSI\tOBSERVADO\t\n"
                + "msg\tA-0002\tAVISO\tabrir\tfamilia-1\t%ZZ\t1733700001\tOBSERVADO\tSIN_CSI\tOBSERVADO\t\n");
        AlertCenter.resetForTests();

        assertEquals(1, AlertCenter.outbox(c).messages.size());
        assertEquals("A-0001", AlertCenter.outbox(c).messages.get(0).alertaId);
        assertEquals("texto bueno", AlertCenter.outbox(c).messages.get(0).texto);
        http.respond(true);
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
    }

    @Test
    public void estadoCorruptoDeLaColaNoImpideArrancar() {
        LazarilloStore.setAlertOutboxState(c, "basura\nsin\tmagia\nmsg\t1\t2");
        // Al crear el motor se intenta restaurar: tolerante, cola vacía.
        assertEquals(0, AlertCenter.outbox(c).messages.size());
        assertEquals(0, FamilySyncClient.uploadAlertMessages(c));
    }

    @Test
    public void offsetMayorQueLaColaSeReinicia() {
        // Tras reinicio del proceso la cola en memoria empieza vacía pero el
        // offset persiste: sin corrección no se subiría nada nunca más.
        LazarilloStore.setAlertUploadOffset(c, 7);
        AlertCenter.outbox(c).enqueue(msg("A-0009", "abrir", 1_733_700_000L, "pantalla-mayor"));
        assertEquals(1, FamilySyncClient.uploadAlertMessages(c));
        assertEquals(1, LazarilloStore.alertUploadOffset(c));
        assertTrue(http.calls.get(0).body.contains("A-0009"));
    }
}
