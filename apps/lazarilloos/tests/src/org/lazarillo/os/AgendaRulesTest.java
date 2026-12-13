package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** Agenda: texto seguro y avisos víspera/mismo día con escalado (PR4). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AgendaRulesTest {

    @Test
    public void normalEventTextIsOk() {
        assertNull(AgendaRules.textProblem("Médico de cabecera", "Centro de salud"));
        assertNull(AgendaRules.textProblem("Cumpleaños de Lucía", null));
    }

    @Test
    public void linksAndPhonesAreRefused() {
        assertNotNull(AgendaRules.textProblem("Entra en www.banco-falso.com", ""));
        assertNotNull(AgendaRules.textProblem("Llama al 612 345 678", ""));
        assertNotNull(AgendaRules.textProblem("", "Casa"));
    }

    @Test
    public void eveAndDayNotices() {
        assertEquals(AgendaRules.Notice.EVE, AgendaRules.noticeDue(24 * 60, false, false));
        assertEquals(AgendaRules.Notice.DAY, AgendaRules.noticeDue(120, false, false));
        assertEquals(AgendaRules.Notice.NONE, AgendaRules.noticeDue(72 * 60, false, false));
    }

    @Test
    public void ackStopsEverythingAndEscalationIsOnce() {
        assertEquals(AgendaRules.Notice.NONE, AgendaRules.noticeDue(120, true, false));
        assertEquals(AgendaRules.Notice.ESCALATE_FAMILY,
                AgendaRules.noticeDue(-30, false, false));
        assertEquals(AgendaRules.Notice.NONE, AgendaRules.noticeDue(-30, false, true));
        assertEquals(AgendaRules.Notice.NONE, AgendaRules.noticeDue(-24 * 60, false, false));
    }
}
