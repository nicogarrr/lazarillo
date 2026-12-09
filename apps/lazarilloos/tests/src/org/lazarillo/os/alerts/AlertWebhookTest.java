package org.lazarillo.os.alerts;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.LazarilloStore;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * P1 (9 dic 2026): canal real configurable (webhook/ntfy) con HTTP falso.
 * Sin configuración es un no-op; con ella, POST HTTPS con JSON y token.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AlertWebhookTest {

    private static final class Call {
        final String url, body, bearer;
        Call(String url, String body, String bearer) {
            this.url = url; this.body = body; this.bearer = bearer;
        }
    }

    private static final class FakeHttp implements AlertWebhook.Http {
        final List<Call> calls = new ArrayList<>();
        @Override public int post(String url, String body, String bearer) {
            calls.add(new Call(url, body, bearer));
            return 200;
        }
    }

    private Context c;
    private FakeHttp http;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        http = new FakeHttp();
        AlertWebhook.setHttpHookForTests(http, true);
        LazarilloStore.setAlertWebhook(c, "", "", "");
        LazarilloStore.setElderId(c, "carmen-a1b2c3");
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "");
    }

    @After
    public void tearDown() {
        AlertWebhook.setHttpHookForTests(null, false);
        LazarilloStore.setAlertWebhook(c, "", "", "");
    }

    private static AlertEngine.Message message() {
        AlertEngine.Message m = new AlertEngine.Message();
        m.alertaId = "A-0001";
        m.nivel = AlertEngine.AVISO;
        m.accion = "abrir";
        m.destinatarios = Arrays.asList("familia-1", "familia-2");
        m.texto = AlertEngine.MARCA + " Carmen ha pulsado AYUDA. " + AlertEngine.ETIQUETA;
        m.t = 1_733_700_000L;
        m.certeza = "OBSERVADO";
        m.fall = "OBSERVADO";
        return m;
    }

    @Test
    public void webhookConfiguradoRecibeJsonYToken() {
        LazarilloStore.setAlertWebhook(c, "https://hooks.example.com/lazarillo", "token-secreto", "");
        AlertWebhook.dispatch(c, Collections.singletonList(message()));

        assertEquals(1, http.calls.size());
        Call call = http.calls.get(0);
        assertEquals("https://hooks.example.com/lazarillo", call.url);
        assertEquals("token-secreto", call.bearer);
        assertTrue(call.body.contains("\"alerta_id\":\"A-0001\""));
        assertTrue(call.body.contains("\"elder_id\":\"carmen-a1b2c3\""));
        assertTrue(call.body.contains("\"texto\""));
        assertTrue(call.body.contains("familia-1"));
    }

    @Test
    public void ntfyUsaElTemaYTextoPlano() {
        LazarilloStore.setAlertWebhook(c, "", "", "lazarillo-carmen");
        AlertWebhook.dispatch(c, Collections.singletonList(message()));

        assertEquals(1, http.calls.size());
        Call call = http.calls.get(0);
        assertEquals("https://ntfy.sh/lazarillo-carmen", call.url);
        assertTrue(call.body.contains("Carmen ha pulsado AYUDA"));
        assertTrue(call.body.contains(AlertEngine.MARCA));
    }

    @Test
    public void sinConfiguracionNoLlamaANadie() {
        AlertWebhook.dispatch(c, Collections.singletonList(message()));
        assertTrue(http.calls.isEmpty());
    }
}
