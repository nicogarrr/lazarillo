package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * MedConfirmPolicy: confirmation per occurrence and escalation to the family after the window.
 * Absolute epoch minutes, so the after-midnight dose is a plain subtraction.
 */
public final class MedConfirmPolicyTest {

    private static final long NINE = 9 * 60L;          // 09:00 as epoch minutes of a test day
    private static final long NINE_PM = 21 * 60L;      // 21:00, the second dose of the day

    @Test public void windowChoicesAndDefault() {
        assertEquals(30, MedConfirmPolicy.normalizeWindow(30));
        assertEquals(60, MedConfirmPolicy.normalizeWindow(60));
        assertEquals(120, MedConfirmPolicy.normalizeWindow(120));
        assertEquals(MedConfirmPolicy.DEFAULT_WINDOW_MIN, MedConfirmPolicy.normalizeWindow(45));
        assertEquals(MedConfirmPolicy.DEFAULT_WINDOW_MIN, MedConfirmPolicy.normalizeWindow(0));
        assertEquals(MedConfirmPolicy.DEFAULT_WINDOW_MIN, MedConfirmPolicy.normalizeWindow(-30));
    }

    @Test public void upcomingDueEscalateBoundaries() {
        assertEquals(MedConfirmPolicy.State.UPCOMING,
                MedConfirmPolicy.state(NINE, NINE - 1, false, false, 60));
        assertEquals(MedConfirmPolicy.State.DUE,
                MedConfirmPolicy.state(NINE, NINE, false, false, 60));
        assertEquals(MedConfirmPolicy.State.DUE,
                MedConfirmPolicy.state(NINE, NINE + 59, false, false, 60));
        assertEquals(MedConfirmPolicy.State.ESCALATE,
                MedConfirmPolicy.state(NINE, NINE + 60, false, false, 60));
        assertEquals(MedConfirmPolicy.State.ESCALATE,
                MedConfirmPolicy.state(NINE, NINE + 600, false, false, 60));
        // A shorter chosen window escalates sooner; an invalid one falls back to 60.
        assertEquals(MedConfirmPolicy.State.ESCALATE,
                MedConfirmPolicy.state(NINE, NINE + 30, false, false, 30));
        assertEquals(MedConfirmPolicy.State.DUE,
                MedConfirmPolicy.state(NINE, NINE + 30, false, false, 45));
    }

    @Test public void confirmingOneDoseLeavesTheOtherAlone() {
        // 09:00 confirmed, 21:00 still ahead: only the morning occurrence is confirmed.
        assertEquals(MedConfirmPolicy.State.CONFIRMED,
                MedConfirmPolicy.state(NINE, NINE + 5, true, false, 60));
        assertEquals(MedConfirmPolicy.State.UPCOMING,
                MedConfirmPolicy.state(NINE_PM, NINE + 5, false, false, 60));
        // And the evening dose escalates on its own clock if it is never confirmed.
        assertEquals(MedConfirmPolicy.State.ESCALATE,
                MedConfirmPolicy.state(NINE_PM, NINE_PM + 61, false, false, 60));
    }

    @Test public void fastingNeverConfirmsNorEscalates() {
        assertEquals(MedConfirmPolicy.State.FASTING,
                MedConfirmPolicy.state(NINE, NINE + 600, false, true, 30));
        assertEquals(MedConfirmPolicy.State.FASTING,
                MedConfirmPolicy.state(NINE, NINE + 600, true, true, 30));
        assertFalse(MedConfirmPolicy.shouldEscalate(MedConfirmPolicy.State.FASTING, false));
    }

    @Test public void escalationIsOncePerOccurrence() {
        assertTrue(MedConfirmPolicy.shouldEscalate(MedConfirmPolicy.State.ESCALATE, false));
        assertFalse(MedConfirmPolicy.shouldEscalate(MedConfirmPolicy.State.ESCALATE, true));
        assertFalse(MedConfirmPolicy.shouldEscalate(MedConfirmPolicy.State.DUE, false));
        assertFalse(MedConfirmPolicy.shouldEscalate(MedConfirmPolicy.State.CONFIRMED, false));
    }

    @Test public void occurrenceKeySeparatesDosesAndDays() {
        String morning = MedConfirmPolicy.occurrenceKey("row-a", "2026-12-13", "9:00");
        assertEquals("row-a|2026-12-13|09:00", morning);
        assertFalse(morning.equals(
                MedConfirmPolicy.occurrenceKey("row-b", "2026-12-13", "21:00")));
        assertFalse(morning.equals(
                MedConfirmPolicy.occurrenceKey("row-a", "2026-12-14", "09:00")));
        assertEquals(morning, MedConfirmPolicy.occurrenceKey("row-a", "2026-12-13", "09:00"));
    }

    @Test public void snoozeIsCappedAndDoesNotMoveEscalation() {
        assertTrue(MedConfirmPolicy.canSnooze(0));
        assertTrue(MedConfirmPolicy.canSnooze(1));
        assertFalse(MedConfirmPolicy.canSnooze(2));
        assertFalse(MedConfirmPolicy.canSnooze(3));
        assertEquals(NINE, MedConfirmPolicy.nextRingMin(NINE, 0));
        assertEquals(NINE + 15, MedConfirmPolicy.nextRingMin(NINE, 1));
        assertEquals(NINE + 30, MedConfirmPolicy.nextRingMin(NINE, 2));
        // Even after two snoozes the window still ends 60 minutes after the scheduled time.
        assertEquals(MedConfirmPolicy.State.ESCALATE,
                MedConfirmPolicy.state(NINE, NINE + 60, false, false, 60));
    }

    @Test public void doseBeforeMidnightEscalatesAfterMidnight() {
        long late = 23 * 60L + 30;                 // 23:30
        long afterMidnight = 24 * 60L + 15;        // 00:15 of the next day, same epoch scale
        assertEquals(MedConfirmPolicy.State.DUE,
                MedConfirmPolicy.state(late, afterMidnight, false, false, 60));
        assertEquals(MedConfirmPolicy.State.ESCALATE,
                MedConfirmPolicy.state(late, afterMidnight + 15, false, false, 60));
    }

    @Test public void lateConfirmationUpdatesTheNotice() {
        assertFalse(MedConfirmPolicy.confirmedLate(NINE, NINE + 59, 60));
        assertTrue(MedConfirmPolicy.confirmedLate(NINE, NINE + 60, 60));
        assertEquals("Sin confirmar: Sintrom de las 09:00",
                MedConfirmPolicy.escalationText("  Sintrom ", "9:00"));
        assertEquals("Confirmada a las 10:15: Sintrom de las 09:00",
                MedConfirmPolicy.confirmedLateText("Sintrom", "09:00", "10:15"));
        assertEquals("Sin confirmar: Medicina de las 09:00",
                MedConfirmPolicy.escalationText("", "09:00"));
    }
}
