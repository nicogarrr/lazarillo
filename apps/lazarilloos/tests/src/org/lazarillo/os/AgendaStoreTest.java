package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.json.JSONObject;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.time.LocalDateTime;
import java.util.Collections;

/**
 * Flag seguro de la agenda y acks locales (docs/AGENDA.md §6): apagado
 * por defecto no hay citas ni tarjeta; apagar borra las copias; el ack
 * sube con todas las claves y la confirmación nunca se infiere.
 * Robolectric, sin móvil real.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AgendaStoreTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AgendaStore.disableAndClear(c);
        LazarilloStore.setElderProfile(c, "demo", "Demo", "");
    }

    private AgendaRules.Event event() {
        AgendaRules.Event e = new AgendaRules.Event();
        e.id = AgendaRules.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b");
        e.title = "Médico de cabecera";
        e.place = "Centro de salud";
        e.dateIso = "2026-12-20";
        e.timeHm = "10:00";
        e.leadMinutes = 60;
        e.versionAt = 1_700_000_000_000L;
        e.scheduleChangedAt = "2026-12-13T10:00:00+00:00";
        return e;
    }

    @Test
    public void flagApagadoPorDefectoSinCitas() {
        assertFalse(AgendaStore.enabled(c));
        AgendaStore.saveEvents(c, Collections.singletonList(event()));
        assertTrue("con el flag apagado no se enseñan citas",
                AgendaStore.events(c).isEmpty());
        assertEquals("agenda:off", AgendaStore.contentKey(c));
    }

    @Test
    public void apagarBorraCopiasLocalesYColas() {
        AgendaStore.setEnabled(c, true);
        AgendaStore.bindElder(c, "demo");
        AgendaStore.saveEvents(c, Collections.singletonList(event()));
        assertEquals(1, AgendaStore.events(c).size());
        AgendaStore.disableAndClear(c);
        assertFalse(AgendaStore.enabled(c));
        AgendaStore.setEnabled(c, true);
        assertTrue("al reencender no resucitan copias viejas",
                AgendaStore.events(c).isEmpty());
        assertEquals(0, AgendaStore.ackQueue(c).length());
    }

    @Test
    public void cambioDeMayorBorraLaAgenda() {
        AgendaStore.setEnabled(c, true);
        AgendaStore.bindElder(c, "demo");
        AgendaStore.saveEvents(c, Collections.singletonList(event()));
        AgendaStore.bindElder(c, "otro-mayor");
        assertTrue(AgendaStore.events(c).isEmpty());
    }

    @Test
    public void ackConTodasLasClavesYConfirmacionExplicita() throws Exception {
        AgendaStore.setEnabled(c, true);
        AgendaStore.bindElder(c, "demo");
        AgendaRules.Event e = event();
        AgendaStore.saveEvents(c, Collections.singletonList(e));
        AgendaRules.NoticeWindow day = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 20, 9, 15)).get(0);

        // Confirmar antes de que se dé el aviso no cuenta (§3).
        AgendaStore.recordConfirmed(c, day, "tap");
        assertFalse(AgendaStore.ackState(c, day.ackKey()).confirmed());

        AgendaStore.recordNoticeGiven(c, day);
        AgendaStore.recordSeen(c, day);
        // Abrir la tarjeta no confirma.
        assertFalse(AgendaStore.ackState(c, day.ackKey()).confirmed());
        assertEquals(1, AgendaStore.ackQueue(c).length());
        JSONObject payload = AgendaStore.ackQueue(c).getJSONObject(0);
        assertTrue(payload.has("day_before_at") && payload.isNull("day_before_at"));
        assertFalse(payload.isNull("same_day_at"));
        assertTrue(payload.has("spoken_at") && payload.isNull("spoken_at"));
        assertFalse(payload.isNull("seen_at"));
        assertTrue(payload.has("confirmed_at") && payload.isNull("confirmed_at"));
        assertTrue(payload.has("phone_zone"));

        AgendaStore.recordConfirmed(c, day, "tap");
        assertTrue(AgendaStore.ackState(c, day.ackKey()).confirmed());
        assertEquals("tap", AgendaStore.ackState(c, day.ackKey()).confirmMethod);
        // Misma clave cita+día: la cola no duplica.
        assertEquals(1, AgendaStore.ackQueue(c).length());
        assertFalse(AgendaStore.ackQueue(c).getJSONObject(0).isNull("confirmed_at"));
    }

    @Test
    public void memoriaDeVersionesYBorrado() {
        AgendaStore.setEnabled(c, true);
        AgendaStore.bindElder(c, "demo");
        AgendaStore.rememberVersion(c, "id-1", 100L, false);
        AgendaStore.rememberVersion(c, "id-1", 50L, false);
        assertEquals(100L, AgendaStore.seenVersion(c, "id-1"));
        AgendaStore.rememberVersion(c, "id-1", 100L, true);
        assertEquals(100L, AgendaStore.deletedVersion(c, "id-1"));
    }
}
