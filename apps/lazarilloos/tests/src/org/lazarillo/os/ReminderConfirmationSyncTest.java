package org.lazarillo.os;

import static org.junit.Assert.*;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Contrato de sincronización con perfiles sintéticos y transporte en memoria, sin red. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class ReminderConfirmationSyncTest {
    private static final String OWNER = "perfil-prueba";
    private static final String DATE = "2026-12-10";
    private static final String TITLE = "Taller & reunión";
    private Context app;
    private LazarilloStore.ReminderItem done;

    @Before public void setup() {
        app = RuntimeEnvironment.getApplication();
        LazarilloStore.setElderProfile(app, OWNER, "Prueba", "");
        done = new LazarilloStore.ReminderItem("a", "09:00", TITLE, "", "", false, DATE);
        save(done);
    }

    private void save(LazarilloStore.ReminderItem r) {
        LazarilloStore.saveReminders(app, Collections.singletonList(r));
    }

    private JSONObject row(String date) throws Exception {
        return new JSONObject().put("id", "a").put("elder_id", OWNER).put("time_hm", "09:00")
                .put("title", TITLE).put("kind", "medication").put("confirmed_date", date);
    }

    private String pull(JSONObject row) throws Exception {
        assertEquals(1, FamilySyncClient.applyReminderRows(app, OWNER, new JSONArray().put(row)));
        return LazarilloStore.findReminder(app, "a").confirmedDate;
    }

    @Test public void sincronizarNoHeredaLaConfirmacionAlEditarConMismaId() throws Exception {
        assertEquals(DATE, pull(row("")));
        assertEquals("", pull(row("").put("title", "Otra cita")));
        save(done);
        assertEquals("", pull(row("").put("kind", "alarm")));
        save(done);
        assertEquals("", pull(row("").put("time_hm", "10:00")));
        save(done);
        assertEquals("", pull(row("").put("is_fasting_alert", true).put("fasting_date", DATE)));
        save(done);
        assertEquals("2026-12-11", pull(row("2026-12-11")));
    }

    @Test public void unaDescargaDeOtroPerfilNoReemplazaLaLista() throws Exception {
        LazarilloStore.setElderId(app, "otro");
        assertEquals(-1, FamilySyncClient.applyReminderRows(app, OWNER, new JSONArray()));
        assertEquals(DATE, LazarilloStore.findReminder(app, "a").confirmedDate);
    }

    @Test public void unaFechaLocalMasRecienteNoRetrocedeAunqueCambieElReloj() {
        LazarilloStore.ReminderItem later = done.withConfirmedDate("2999-01-01");
        save(later);
        assertFalse(LazarilloStore.confirmIfCurrent(app, later, OWNER, LazarilloStore.reminderDay()));
        assertEquals(later.confirmedDate, LazarilloStore.findReminder(app, "a").confirmedDate);
    }

    private void send(FamilySyncClient.Http fake) throws Exception {
        FamilySyncClient.sendConfirmation(app, done, OWNER, "https://example.invalid", "fake", fake);
    }

    @Test public void anteEdicionRemotaAusenciaFalloODuplicadoNoEscribe() throws Exception {
        JSONObject edited = row("").put("title", "Cambio remoto");
        for (String raw : new String[]{new JSONArray().put(edited).toString(), "[]", null,
                new JSONArray().put(row("")).put(row("")).toString()}) {
            List<String> methods = new ArrayList<>();
            send((url, method, key, body, prefer) -> {
                methods.add(method);
                return raw;
            });
            assertEquals(Collections.singletonList("GET"), methods);
        }
    }

    @Test public void cambioDePerfilDuranteLaLecturaNoEnviaElPatch() throws Exception {
        List<String> methods = new ArrayList<>();
        send((url, method, key, body, prefer) -> {
            methods.add(method);
            LazarilloStore.setElderId(app, "otro");
            return new JSONArray().put(row("")).toString();
        });
        assertEquals(Collections.singletonList("GET"), methods);
    }

    @Test public void patchCondicionalSinTituloNiFechaRecalculada() throws Exception {
        List<String> methods = new ArrayList<>();
        send((url, method, key, body, prefer) -> {
            methods.add(method);
            assertFalse(url.contains("Taller"));
            assertTrue(url.contains("&active=eq.true&kind=eq.medication"));
            assertTrue(url.contains("&is_fasting_alert=eq.false"));
            assertTrue(url.contains("&confirmed_date=lt." + DATE));
            if ("GET".equals(method)) {
                assertTrue(url.endsWith("&select=title"));
                return new JSONArray().put(row("")).toString();
            }
            assertEquals("PATCH", method);
            assertEquals("return=minimal", prefer);
            assertEquals(1, new JSONObject(body).length());
            assertEquals(DATE, new JSONObject(body).getString("confirmed_date"));
            return "";
        });
        assertEquals(java.util.Arrays.asList("GET", "PATCH"), methods);
    }

    @Test public void laHoraDeAlarmaSoloSigueALaFilaRealmenteMarcadaYNuncaReintenta() throws Exception {
        done = new LazarilloStore.ReminderItem("a", "09:00", TITLE, "", "", false, DATE, "",
                "alarm", "elder", "");
        save(done);
        for (String answer : new String[]{null, "[]", "[{\"id\":\"b\"}]", "[{\"id\":\"a\"}]"}) {
            List<String> fields = new ArrayList<>();
            send((url, method, key, body, prefer) -> {
                assertTrue(url.contains("&kind=eq.alarm&created_by=eq.elder"));
                if ("GET".equals(method)) return new JSONArray().put(row("").put("kind", "alarm")).toString();
                JSONObject payload = new JSONObject(body);
                assertEquals(1, payload.length());
                if (payload.has("confirmed_date")) {
                    fields.add("fecha");
                    assertEquals("return=representation", prefer);
                    assertTrue(url.endsWith("&confirmed_date=lt." + DATE + "&select=id"));
                    return answer;
                }
                fields.add("hora");
                assertTrue(payload.has("confirmed_at"));
                assertTrue(url.endsWith("&confirmed_date=eq." + DATE));
                return null; // p.ej., servidor sin confirmed_at: no repetir ninguna marca
            });
            if ("[{\"id\":\"a\"}]".equals(answer)) {
                assertEquals(java.util.Arrays.asList("fecha", "hora"), fields);
            } else {
                assertEquals(Collections.singletonList("fecha"), fields);
            }
        }
    }
}
