package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

/**
 * P1 (9 dic 2026): los acuses de la familia en elder_alert_messages
 * (acknowledged_at / resolved_at) llegan al motor: deja de escalar o se
 * cierra la alerta. HTTP falso, sin Supabase real.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AlertAckTest {

    private static final class Call {
        final String url, method;
        Call(String url, String method) { this.url = url; this.method = method; }
    }

    private static final class FakeHttp implements FamilySyncClient.Http {
        final List<Call> calls = new ArrayList<>();
        String response = "[]";
        @Override public String json(String url, String method, String apiKey,
                                     String jsonBody, String prefer) {
            calls.add(new Call(url, method));
            return response;
        }
    }

    private Context c;
    private FakeHttp http;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AlertCenter.resetForTests();
        c.getSharedPreferences("lazarillo_os_v2", Context.MODE_PRIVATE).edit().clear().commit();
        LazarilloStore.setSupabaseConfig(c, "https://proyecto.supabase.co", "anon-simulada");
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "");
        LazarilloStore.setAlertWebhook(c, "", "", "");
        http = new FakeHttp();
        FamilySyncClient.setHttpHookForTests(http);
    }

    @After
    public void tearDown() {
        FamilySyncClient.setHttpHookForTests(null);
        AlertCenter.resetForTests();
    }

    private String abrirAviso() {
        long t = System.currentTimeMillis() / 1000L;
        long mono = android.os.SystemClock.elapsedRealtime() / 1000L;
        AlertEngine.Event e = new AlertEngine.Event();
        e.source = "sos";
        e.type = "pulsado";
        e.tag = "carmen-a1b2c3";
        e.evidenceT = t;
        e.confirmadoPorMayor = true;
        AlertCenter.procesar(c, e, t, mono, AlertCenter.bootCount(c));
        return AlertCenter.engine(c).abiertas().get(0).id;
    }

    @Test
    public void acknowledgedAtFrenaElEscalado() {
        String id = abrirAviso();
        http.response = "[{\"alerta_id\":\"" + id + "\",\"acknowledged_at\":\""
                + Instant.now() + "\",\"resolved_at\":null}]";

        assertEquals(1, FamilySyncClient.pullAlertAcks(c));
        AlertEngine.Alert a = AlertCenter.engine(c).abiertas().get(0);
        assertNotNull("la alerta queda con acuse", a.ackT);

        long t = System.currentTimeMillis() / 1000L;
        long mono = android.os.SystemClock.elapsedRealtime() / 1000L;
        assertTrue("un acuse detiene el escalado", AlertCenter.tick(c, t + 1000, mono + 1000).isEmpty());
        assertTrue("la URL consulta las columnas de acuse",
                http.calls.get(0).url.contains("elder_alert_messages"));
        assertTrue(http.calls.get(0).url.contains("acknowledged_at"));
    }

    @Test
    public void resolvedAtCierraLaAlerta() {
        String id = abrirAviso();
        http.response = "[{\"alerta_id\":\"" + id + "\",\"acknowledged_at\":null,"
                + "\"resolved_at\":\"" + Instant.now() + "\"}]";

        assertTrue(FamilySyncClient.pullAlertAcks(c) >= 1);
        assertTrue("resolved_at cierra la alerta abierta",
                AlertCenter.engine(c).abiertas().isEmpty());
    }

    @Test
    public void sinNubeNoConsulta() {
        LazarilloStore.setSupabaseConfig(c, "", "");
        assertEquals(0, FamilySyncClient.pullAlertAcks(c));
        assertTrue(http.calls.isEmpty());
    }
}
