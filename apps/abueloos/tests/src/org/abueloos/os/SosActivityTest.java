package org.abueloos.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.widget.Button;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import org.abueloos.os.alerts.AlertCenter;
import org.abueloos.os.alerts.AlertEngine;

/**
 * Mejora 5 (cableado) + C1 (9-dic-2026): la pantalla AYUDA da 30 s de
 * confirmación y, si el mayor pide ayuda (o no toca nada), el AlertEngine
 * abre el AVISO con su escalado. C1: mientras no haya canal real, la
 * pantalla NUNCA promete un aviso que no llega y ofrece llamada real
 * (familia / 112) siempre visible. "ESTOY BIEN" no avisa a nadie.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class SosActivityTest {

    @Before
    public void reset() {
        AlertCenter.resetForTests();
    }

    @Test
    public void screenRendersWithCountdownAndBothButtons() throws Exception {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        Screenshot.capture(a.getWindow().getDecorView(), "mejora5-sos-confirmacion");
        // C1: la pantalla dice la verdad ANTES de decidir.
        assertTrue(a.statusTextForTests().contains("NO avisa a nadie"));
        assertTrue(a.statusTextForTests().contains("PRUEBA"));
        assertTrue(a.callButtonsVisibleForTests());
    }

    @Test
    public void estoyBienDoesNotAlertAnyone() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        click(a, "ESTOY BIEN");
        assertTrue(a.statusTextForTests().contains("No hemos avisado a nadie"));
        assertTrue(AlertCenter.outbox(a).messages.isEmpty());
        assertTrue(AlertCenter.engine(a).abiertas().isEmpty());
    }

    @Test
    public void necesitoAyudaOpensAvisoAndEscalates() throws Exception {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        click(a, "NECESITO AYUDA");
        // C1: tras pedir ayuda el texto sigue siendo honesto y los botones
        // de llamada real quedan a la vista.
        assertTrue(a.statusTextForTests().contains("NO hemos avisado a nadie"));
        assertTrue(a.callButtonsVisibleForTests());
        AlertEngine eng = AlertCenter.engine(a);
        assertEquals(1, eng.abiertas().size());
        assertEquals(AlertEngine.AVISO, eng.abiertas().get(0).nivel);
        assertEquals("sos", eng.abiertas().get(0).regla);
        assertEquals(1, AlertCenter.outbox(a).messages.size());
        assertEquals(AlertEngine.AVISO, AlertCenter.outbox(a).messages.get(0).nivel);

        // 30 s después sin acuse: paso de confirmación; a los 930 s: familia 1+2.
        long t0 = AlertCenter.outbox(a).messages.get(0).t;
        // tras_s corre desde la escalada anterior: confirmación a t0+30, familia 1+2 a t0+30+930.
        // C3c: los plazos corren en el reloj monótono; el test lo avanza en
        // la misma base con la que la activity abrió el aviso.
        long mono0 = android.os.SystemClock.elapsedRealtime() / 1000L;
        assertEquals(1, eng.tick(t0 + 30, mono0 + 30).size());
        assertEquals(1, eng.tick(t0 + 960, mono0 + 960).size());
        Screenshot.capture(a.getWindow().getDecorView(), "mejora5-sos-avisando");
    }

    @Test
    public void countdownReachingZeroNeedsHelp() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        // Avanza el reloj de la pantalla más allá de la confirmación.
        Robolectric.getForegroundThreadScheduler().advanceBy(31, java.util.concurrent.TimeUnit.SECONDS);
        assertTrue(a.statusTextForTests().contains("NO hemos avisado a nadie"));
        assertEquals(1, AlertCenter.engine(a).abiertas().size());
    }

    private static void click(SosActivity a, String text) {
        walk(a.getWindow().getDecorView(), text);
    }

    private static void walk(android.view.View v, String text) {
        if (v instanceof Button && text.equals(((Button) v).getText().toString())) {
            v.performClick();
            return;
        }
        if (v instanceof android.view.ViewGroup) {
            android.view.ViewGroup g = (android.view.ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) walk(g.getChildAt(i), text);
        }
    }
}
