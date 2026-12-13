package org.lazarillo.os;

import static org.junit.Assert.assertEquals;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** Escalado de medicinas sin confirmar (PR2 AbueloOS v0.3.0, mejora LazarilloOs). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MedEscalationTest {

    @Test
    public void confirmedNeverEscalates() {
        assertEquals(MedEscalation.Action.NONE,
                MedEscalation.decide(120, true, false, false));
    }

    @Test
    public void beforeRewarnWindowNothing() {
        assertEquals(MedEscalation.Action.NONE,
                MedEscalation.decide(-5, false, false, false));
        assertEquals(MedEscalation.Action.NONE,
                MedEscalation.decide(29, false, false, false));
    }

    @Test
    public void rewarnsElderAt30() {
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(30, false, false, false));
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(59, false, false, false));
    }

    @Test
    public void snoozeSuppressesRewarnButNotEscalation() {
        assertEquals(MedEscalation.Action.NONE,
                MedEscalation.decide(45, false, true, false));
        assertEquals(MedEscalation.Action.ESCALATE_FAMILY,
                MedEscalation.decide(75, false, true, false));
    }

    @Test
    public void escalatesOnceToFamily() {
        assertEquals(MedEscalation.Action.ESCALATE_FAMILY,
                MedEscalation.decide(60, false, false, false));
        // Ya avisada la familia: solo reaviso en el móvil, no otro aviso.
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(90, false, false, true));
    }

    @Test
    public void tooLateDoesNotEscalate() {
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(361, false, false, false));
    }

    @Test
    public void window30EscalatesAt30WithoutRewarn() {
        assertEquals(MedEscalation.Action.NONE,
                MedEscalation.decide(29, false, false, false, 30));
        assertEquals(MedEscalation.Action.ESCALATE_FAMILY,
                MedEscalation.decide(30, false, false, false, 30));
        // Ya avisada la familia: reaviso en el móvil, no otro aviso.
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(90, false, false, true, 30));
    }

    @Test
    public void window120RewarnsAt30AndEscalatesAt120() {
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(30, false, false, false, 120));
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(119, false, false, false, 120));
        assertEquals(MedEscalation.Action.ESCALATE_FAMILY,
                MedEscalation.decide(120, false, false, false, 120));
        // El snooze suprime el reaviso pero nunca retrasa a la familia.
        assertEquals(MedEscalation.Action.NONE,
                MedEscalation.decide(45, false, true, false, 120));
        assertEquals(MedEscalation.Action.ESCALATE_FAMILY,
                MedEscalation.decide(130, false, true, false, 120));
    }

    @Test
    public void invalidWindowFallsBackTo60() {
        assertEquals(60, MedEscalation.normalizeWindow(45));
        assertEquals(60, MedEscalation.normalizeWindow(0));
        assertEquals(MedEscalation.Action.REWARN_ELDER,
                MedEscalation.decide(45, false, false, false, 45));
        assertEquals(MedEscalation.Action.ESCALATE_FAMILY,
                MedEscalation.decide(60, false, false, false, 999));
    }
}
