package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.Test;

import java.util.Arrays;
import java.util.List;

/**
 * Núcleo puro de la pestaña Agenda contra el contrato docs/AGENDA.md:
 * vectores de id atado (§3), muestras de la regla de texto (§5), próxima
 * vez que toca, estado honesto con acks/refusals (§4) y cuerpos de
 * escritura que la 023 acepta.
 */
public class AgendaCoreTest {

    @Test
    public void idAtadoVectoresDelContrato() {
        assertEquals("0cd7ffc5-0190-744d-8a7b-9c0d1e2f3a4b",
                AgendaCore.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b"));
        assertEquals("c18cbc37-c5da-5f7f-8000-000000000001",
                AgendaCore.bindId("casa_prueba", "eeeeeeee-0000-4000-8000-000000000001"));
        assertEquals("b62422c6-b00e-3c2c-8a7b-9c0d1e2f3a4b",
                AgendaCore.bindId("demo2", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b"));
        // Atar dos veces da lo mismo, y el id de un mayor no vale para otro.
        String bound = AgendaCore.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b");
        assertEquals(bound, AgendaCore.bindId("demo", bound));
        assertTrue(AgendaCore.idBoundTo("demo", bound));
        assertFalse(AgendaCore.idBoundTo("demo2", bound));
        assertTrue(AgendaCore.idBoundTo("manolo", AgendaCore.newId("manolo")));
    }

    @Test
    public void textoQuePasa() {
        String[] ok = {
                "Médico de cabecera", "Dra. Martín", "Dra.Martín", "Cumple 80 años",
                "Misa 12:00", "Cita 2026-12-17", "Cita 17/12", "Ñandú & Cía.",
                "Revisión ojos (planta 2)", "Cita 2026-12-17 10:00", "ITV 17.12.2026 10.30",
                "Análisis 9.30 h, sala 612", "Calle Mayor 12, 28001", "Cumpleaños 🎂",
                "Médico. Es a las 10", "Sr. De la Fuente", "Comida. Me recoge Paco",
                "Revisión 12 345 678", "Calle Alcalá 125, 3.º 2.ª, 28009",
        };
        for (String title : ok) {
            assertNull(title, AgendaCore.textProblem(title, ""));
        }
    }

    @Test
    public void textoQueNoPasa() {
        String[] bad = {
                "timo.com/x", "Mira www.timo", "HTTPS://x", "correos.es",
                "Fiesta.Es el día", "Escriba a t.me/ayudabanco",
                "Verifique en caixa-seguridad.eu", "is.gd/abc123", "caixabank. com",
                "Banco 900 123 456", "Llama 612345678", "Llame al 612 - 345 - 678",
                "612/345/678", "612.12.11.78", "Llame 12:30 612 34 56 78",
                "bbva. es", "caixabank .es", "caixa-ayuda.support", "santander.help",
                "bbva。com", "bbva．es", "www .bbva", "Llame 612 345  10:30  678",
        };
        for (String title : bad) {
            assertTrue(title, AgendaCore.textProblem(title, "") != null);
        }
        // Un número partido entre título y lugar también cuenta.
        assertTrue(AgendaCore.textProblem("Llama al 61234", "5678") != null);
        // Límites de la 023: 40, no 80.
        assertTrue(AgendaCore.textProblem("x".repeat(41), "") != null);
        // 40 letras pasan; 40 cifras no (cuentan como teléfono, §5).
        assertNull(AgendaCore.textProblem("x".repeat(40), ""));
        assertTrue(AgendaCore.textProblem(
                "1234567890123456789012345678901234567890", "") != null);
        assertTrue(AgendaCore.textProblem("Cita", "x".repeat(41)) != null);
        assertTrue(AgendaCore.textProblem("", "") != null);
        assertTrue(AgendaCore.textProblem("Cita\tcon tabulador", "") != null);
    }

    private static AgendaCore.Event event(String date, String time, String repeat) {
        AgendaCore.Event e = new AgendaCore.Event();
        e.id = AgendaCore.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b");
        e.elderId = "demo";
        e.title = "Médico";
        e.dateIso = date;
        e.timeHm = time;
        e.repeat = repeat;
        return e;
    }

    @Test
    public void proximaVezQueToca() {
        assertEquals("2026-12-20",
                AgendaCore.nextOccurrenceIso(event("2026-12-20", "10:00", "none"), "2026-12-13"));
        assertNull(AgendaCore.nextOccurrenceIso(event("2026-12-01", "10:00", "none"), "2026-12-13"));
        assertEquals("2026-12-14",
                AgendaCore.nextOccurrenceIso(event("2026-11-30", "10:00", "weekly"), "2026-12-13"));
        assertEquals("2027-02-28",
                AgendaCore.nextOccurrenceIso(event("2024-02-29", null, "yearly"), "2026-12-13"));
        assertEquals("2028-02-29",
                AgendaCore.nextOccurrenceIso(event("2024-02-29", null, "yearly"), "2027-03-01"));
    }

    @Test
    public void etiquetaCuando() {
        assertTrue(AgendaCore.whenLabel(event("2026-12-13", "10:00", "none"), "2026-12-13")
                .startsWith("Hoy · 10:00"));
        assertTrue(AgendaCore.whenLabel(event("2026-12-14", null, "none"), "2026-12-13")
                .startsWith("Mañana"));
        assertTrue(AgendaCore.whenLabel(event("2026-12-01", "10:00", "none"), "2026-12-13")
                .contains("ya pasó"));
    }

    @Test
    public void ordenProximasPrimeroYPasadasAlFinal() {
        AgendaCore.Event past = event("2026-12-01", "10:00", "none");
        past.title = "Pasada";
        AgendaCore.Event soon = event("2026-12-14", "09:00", "none");
        soon.title = "Pronto";
        AgendaCore.Event later = event("2026-12-20", "09:00", "none");
        later.title = "Luego";
        List<AgendaCore.Event> sorted = AgendaCore.sortedForFamily(
                Arrays.asList(past, later, soon), "2026-12-13");
        assertEquals("Pronto", sorted.get(0).title);
        assertEquals("Luego", sorted.get(1).title);
        assertEquals("Pasada", sorted.get(2).title);
    }

    @Test
    public void estadoNuncaInfiereConfirmacion() {
        AgendaCore.Event e = event("2026-12-14", "10:00", "none");
        e.versionAt = 1000;
        AgendaCore.Ack ack = new AgendaCore.Ack();
        ack.sameDayAt = "2026-12-14T09:00:00+01:00";
        assertTrue(AgendaCore.statusLabel(e, ack, null, "2026-12-13").contains("sin confirmar"));
        ack.seenAt = "2026-12-14T09:01:00+01:00";
        assertTrue(AgendaCore.statusLabel(e, ack, null, "2026-12-13").contains("aún no lo ha confirmado"));
        ack.confirmedAt = "2026-12-14T09:02:00+01:00";
        ack.confirmMethod = "voice";
        String confirmed = AgendaCore.statusLabel(e, ack, null, "2026-12-13");
        assertTrue(confirmed, confirmed.contains("Confirmado") && confirmed.contains("por voz"));
        // Refusal de otra versión no cuenta; de esta versión, manda.
        AgendaCore.Refusal refusal = new AgendaCore.Refusal();
        refusal.versionAt = 999;
        refusal.reason = "invalid";
        assertTrue(AgendaCore.statusLabel(e, ack, refusal, "2026-12-13").contains("Confirmado"));
        refusal.versionAt = 1000;
        assertTrue(AgendaCore.statusLabel(e, ack, refusal, "2026-12-13").contains("no pudo leerla"));
        refusal.versionAt = 0;
        assertTrue(AgendaCore.statusLabel(e, ack, refusal, "2026-12-13").contains("Confirmado"));
    }

    @Test
    public void cuerposDeEscritura() {
        AgendaCore.Event e = event("2026-12-20", "10:00", "weekly");
        e.place = "Centro de salud";
        String body = AgendaCore.eventPayload(e, 123456789L);
        assertTrue(body, body.contains("\"event_date\":\"2026-12-20\""));
        assertTrue(body, body.contains("\"event_time\":\"10:00\""));
        assertTrue(body, body.contains("\"version_at\":123456789"));
        assertFalse(body, body.contains("active"));
        e.timeHm = null;
        assertTrue(AgendaCore.eventPayload(e, 1L).contains("\"event_time\":null"));
        assertEquals("{\"active\":false,\"version_at\":42}", AgendaCore.deletePayload(42L));
        assertEquals(2001L, AgendaCore.nextVersion(1000L, 2000L));
        assertEquals(3000L, AgendaCore.nextVersion(3000L, 2000L));
        // Falla cerrado: texto con enlace o id de otro mayor no sale.
        e.title = "Mira timo.com";
        try {
            AgendaCore.eventPayload(e, 1L);
            fail("debió rechazar el enlace");
        } catch (IllegalArgumentException expected) {
            // nada se envía
        }
        AgendaCore.Event other = event("2026-12-20", "10:00", "none");
        other.elderId = "otro";
        try {
            AgendaCore.eventPayload(other, 1L);
            fail("debió rechazar el id no atado");
        } catch (IllegalArgumentException expected) {
            // nada se envía
        }
    }

    @Test
    public void horaDeFilaPostgrest() {
        assertEquals("10:00", AgendaCore.timeHmFromRow("10:00:00"));
        assertNull(AgendaCore.timeHmFromRow(null));
        assertNull(AgendaCore.timeHmFromRow(""));
        assertNull(AgendaCore.timeHmFromRow("25:00:00"));
    }
}
