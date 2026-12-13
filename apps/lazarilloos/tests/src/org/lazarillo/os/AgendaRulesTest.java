package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Agenda en el móvil del mayor contra docs/AGENDA.md: regla de texto
 * §5 alineada a 40 (023 y AgendaCore, antes 80 aquí), avisos §7
 * (víspera/día/noche/reintentos), frase de voz y confirmación cerrada.
 * Lógica pura, sin Android ni móvil real.
 */
public class AgendaRulesTest {

    private static AgendaRules.Event event(String date, String time, int lead) {
        AgendaRules.Event e = new AgendaRules.Event();
        e.id = AgendaRules.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b");
        e.title = "Médico de cabecera";
        e.place = "Centro de salud";
        e.dateIso = date;
        e.timeHm = time;
        e.leadMinutes = lead;
        e.versionAt = 1_700_000_000_000L;
        return e;
    }

    @Test
    public void tituloYLugarMaximo40ComoLa023() {
        assertEquals(40, AgendaRules.MAX_TITLE_CHARS);
        assertEquals(40, AgendaRules.MAX_PLACE_CHARS);
        String cuarenta = "1234567890123456789012345678901234567890";
        assertNull(AgendaRules.textProblem(cuarenta.replaceAll("[0-9]", "a"), ""));
        // 41 y 80: antes el quiosco los aceptaba y la nube los rechazaba.
        assertNotNull(AgendaRules.textProblem(cuarenta.replaceAll("[0-9]", "a") + "a", ""));
        assertNotNull(AgendaRules.textProblem("Médico",
                cuarenta.replaceAll("[0-9]", "b") + "b"));
        // Cada carácter cuenta como uno, también un emoji (§5).
        assertNull(AgendaRules.textProblem("Cumpleaños 🎂", ""));
    }

    @Test
    public void textoSeguroMuestrasDelContrato() {
        String[] ok = {"Médico de cabecera", "Dra. Martín", "Cumple 80 años",
                "Misa 12:00", "Cita 2026-12-17", "Médico. Es a las 10",
                "Sr. De la Fuente", "Revisión 12 345 678"};
        for (String t : ok) assertNull(t, AgendaRules.textProblem(t, ""));
        String[] bad = {"timo.com/x", "Mira www.timo", "HTTPS://x", "correos.es",
                "Banco 900 123 456", "Llama 612345678", "612/345/678",
                "bbva. es", "caixabank .es", "www .bbva", "612.12.11.78"};
        for (String t : bad) assertNotNull(t, AgendaRules.textProblem(t, ""));
        // Un teléfono partido entre título y lugar también cuenta.
        assertNotNull(AgendaRules.textProblem("Llama 612 345", "678"));
        assertNotNull(AgendaRules.textProblem("", "Casa"));
    }

    @Test
    public void filaQueNoSabeLeerSeRechazaEntera() {
        AgendaRules.Event e = event("2026-12-20", "10:00", 60);
        assertNull(AgendaRules.rowProblem(e, "demo"));
        assertEquals("invalid", AgendaRules.rowProblem(e, "otro-mayor"));
        e.leadMinutes = 45;
        assertEquals("invalid", AgendaRules.rowProblem(e, "demo"));
        e.leadMinutes = 60;
        e.repeat = "daily";
        assertEquals("invalid", AgendaRules.rowProblem(e, "demo"));
        e.repeat = "none";
        e.title = "Entra en www.banco-falso.com";
        assertEquals("invalid", AgendaRules.rowProblem(e, "demo"));
    }

    @Test
    public void avisosVispera20YDiaConAntelacion() {
        AgendaRules.Event e = event("2026-12-20", "10:00", 60);
        List<AgendaRules.NoticeWindow> eve = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 19, 20, 30));
        assertEquals(1, eve.size());
        assertEquals(AgendaRules.NoticeKind.EVE, eve.get(0).kind);
        assertEquals(LocalDateTime.of(2026, 12, 19, 22, 0), eve.get(0).expiresAt);

        List<AgendaRules.NoticeWindow> day = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 20, 9, 15));
        assertEquals(1, day.size());
        assertEquals(AgendaRules.NoticeKind.DAY, day.get(0).kind);
        assertEquals(LocalDateTime.of(2026, 12, 20, 9, 0), day.get(0).fireAt);
        assertEquals(LocalDateTime.of(2026, 12, 20, 11, 0), day.get(0).expiresAt);

        assertTrue(AgendaRules.dueWindows(Collections.singletonList(e),
                LocalDateTime.of(2026, 12, 18, 20, 30)).isEmpty());
        assertEquals(LocalDateTime.of(2026, 12, 19, 20, 0),
                AgendaRules.nextFireAfter(Collections.singletonList(e),
                        LocalDateTime.of(2026, 12, 18, 12, 0)));
    }

    @Test
    public void todoElDiaAvisaALas10() {
        AgendaRules.Event e = event("2026-12-20", null, 60);
        List<AgendaRules.NoticeWindow> due = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 20, 10, 30));
        assertEquals(1, due.size());
        assertEquals(LocalDateTime.of(2026, 12, 20, 13, 0), due.get(0).expiresAt);
        assertEquals("HOY", AgendaRules.cardWhenLabel(due.get(0), LocalDate.of(2026, 12, 20)));
    }

    @Test
    public void avisoDiurnoQueCaeDeNocheSaleALas7() {
        AgendaRules.Event e = event("2026-12-20", "08:00", 180);
        List<AgendaRules.NoticeWindow> due = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 20, 7, 5));
        assertEquals(1, due.size());
        assertEquals(LocalDateTime.of(2026, 12, 20, 7, 0), due.get(0).fireAt);
    }

    @Test
    public void citaNocturnaAvisaDeNocheComoMucho1hAntes() {
        AgendaRules.Event e = event("2026-12-20", "05:00", 180);
        e.title = "Taxi al aeropuerto";
        List<AgendaRules.NoticeWindow> due = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 20, 4, 15));
        assertEquals(1, due.size());
        assertEquals(LocalDateTime.of(2026, 12, 20, 4, 0), due.get(0).fireAt);
        assertTrue(AgendaRules.voiceAllowed(due.get(0),
                LocalDateTime.of(2026, 12, 20, 4, 15), false, false, true));
        assertEquals("ESTA NOCHE 05:00",
                AgendaRules.cardWhenLabel(due.get(0), LocalDate.of(2026, 12, 20)));
    }

    @Test
    public void nocheSinVozYSilencioSinVoz() {
        AgendaRules.Event e = event("2026-12-20", "10:00", 60);
        AgendaRules.NoticeWindow eve = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 19, 20, 30)).get(0);
        assertTrue(AgendaRules.voiceAllowed(eve,
                LocalDateTime.of(2026, 12, 19, 20, 30), false, false, true));
        assertFalse("ocupada espera", AgendaRules.voiceAllowed(eve,
                LocalDateTime.of(2026, 12, 19, 20, 30), true, false, true));
        assertFalse("silencio temporal", AgendaRules.voiceAllowed(eve,
                LocalDateTime.of(2026, 12, 19, 20, 30), false, true, true));
        assertFalse("timbre no normal", AgendaRules.voiceAllowed(eve,
                LocalDateTime.of(2026, 12, 19, 20, 30), false, false, false));
        assertFalse("de noche no habla una cita diurna", AgendaRules.voiceAllowed(eve,
                LocalDateTime.of(2026, 12, 19, 23, 0), false, false, true));
    }

    @Test
    public void reintentosMas10Mas30Maximo3() {
        AgendaRules.Event e = event("2026-12-20", "10:00", 60);
        AgendaRules.NoticeWindow day = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 20, 9, 0)).get(0);
        LocalDateTime first = LocalDateTime.of(2026, 12, 20, 9, 0);
        assertFalse(AgendaRules.retryDue(first, 1,
                LocalDateTime.of(2026, 12, 20, 9, 9), day, false, false));
        assertTrue(AgendaRules.retryDue(first, 1,
                LocalDateTime.of(2026, 12, 20, 9, 10), day, false, false));
        assertTrue(AgendaRules.retryDue(first, 2,
                LocalDateTime.of(2026, 12, 20, 9, 30), day, false, false));
        assertFalse("máximo 3 locuciones", AgendaRules.retryDue(first, 3,
                LocalDateTime.of(2026, 12, 20, 9, 40), day, false, false));
        assertFalse("confirmada no reintenta", AgendaRules.retryDue(first, 1,
                LocalDateTime.of(2026, 12, 20, 9, 10), day, true, false));
        assertFalse("abrió la tarjeta no reintenta", AgendaRules.retryDue(first, 1,
                LocalDateTime.of(2026, 12, 20, 9, 10), day, false, true));
        assertFalse("tras empezar la cita no reintenta", AgendaRules.retryDue(first, 2,
                LocalDateTime.of(2026, 12, 20, 10, 5), day, false, false));
    }

    @Test
    public void repeticionSemanalYAnual29Febrero() {
        AgendaRules.Event weekly = event("2026-12-07", "10:00", 60);
        weekly.repeat = "weekly";
        assertEquals(LocalDate.of(2026, 12, 21),
                AgendaRules.occurrenceOnOrAfter(weekly, LocalDate.of(2026, 12, 20)));
        AgendaRules.Event yearly = event("2024-02-29", null, 60);
        yearly.repeat = "yearly";
        assertEquals(LocalDate.of(2027, 2, 28),
                AgendaRules.occurrenceOnOrAfter(yearly, LocalDate.of(2027, 1, 1)));
        AgendaRules.Event once = event("2026-12-07", "10:00", 60);
        assertNull(AgendaRules.occurrenceOnOrAfter(once, LocalDate.of(2026, 12, 20)));
    }

    @Test
    public void fraseUnaSolaYMaximo3() {
        AgendaRules.Event e = event("2026-12-20", "10:00", 60);
        AgendaRules.NoticeWindow w = AgendaRules.dueWindows(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 19, 20, 30)).get(0);
        String phrase = AgendaRules.speechPhrase(
                Collections.singletonList(w), LocalDate.of(2026, 12, 19));
        assertEquals("Mañana a las 10:00 tienes Médico de cabecera, "
                + "en Centro de salud. ¿Lo has entendido?", phrase);
        String many = AgendaRules.speechPhrase(Arrays.asList(w, w, w, w),
                LocalDate.of(2026, 12, 19));
        assertTrue(many.contains("Y tienes más cosas en tu agenda."));
        // Cifras largas con pausas, nunca como teléfono.
        assertEquals("Calle Mayor 12, 2, 8, 0, 0, 1",
                AgendaRules.spokenText("Calle Mayor 12, 28001"));
    }

    @Test
    public void confirmacionSoloConjuntoCerrado() {
        assertTrue(AgendaRules.confirmationFromSpeech("sí"));
        assertTrue(AgendaRules.confirmationFromSpeech("¡Vale!"));
        assertTrue(AgendaRules.confirmationFromSpeech("Entendido."));
        assertTrue(AgendaRules.confirmationFromSpeech("de acuerdo"));
        assertFalse(AgendaRules.confirmationFromSpeech("no"));
        assertFalse(AgendaRules.confirmationFromSpeech("sí, pero mañana no puedo"));
        assertFalse(AgendaRules.confirmationFromSpeech(""));
        assertFalse(AgendaRules.confirmationFromSpeech(null));
    }

    @Test
    public void tarjetaHoyMananaEstaNoche() {
        AgendaRules.Event e = event("2026-12-20", "10:00", 60);
        AgendaRules.NoticeWindow w = AgendaRules.upcomingTodayTomorrow(
                Collections.singletonList(e), LocalDateTime.of(2026, 12, 19, 12, 0)).get(0);
        assertEquals("MAÑANA 10:00",
                AgendaRules.cardWhenLabel(w, LocalDate.of(2026, 12, 19)));
        assertEquals("HOY 10:00",
                AgendaRules.cardWhenLabel(w, LocalDate.of(2026, 12, 20)));
    }
}
