package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.widget.Button;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;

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
        Context app = ApplicationProvider.getApplicationContext();
        LazarilloStore.setAlertWebhook(app, "", "", "");
        LazarilloStore.setSosTriggered(app, false);
        SosScheduler.cancel(app);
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

        // M5: el mayor ya pulsó a propósito, así que el paso de confirmación
        // en pantalla (30 s) se salta y la familia llega en su tiempo normal
        // (t0+930). C3c: los plazos corren en el reloj monótono; el test lo
        // avanza en la misma base con la que la activity abrió el aviso.
        long t0 = AlertCenter.outbox(a).messages.get(0).t;
        long mono0 = android.os.SystemClock.elapsedRealtime() / 1000L;
        assertTrue(eng.tick(t0 + 30, mono0 + 30).isEmpty());
        assertEquals(1, eng.tick(t0 + 930, mono0 + 930).size());
        Screenshot.capture(a.getWindow().getDecorView(), "mejora5-sos-avisando");
    }

    @Test
    public void necesitoAyudaEsElBotonGrandeYEstoyBienElSecundario() {
        // M5: "ESTOY BIEN" ya no es el verde grande; lo prominente es pedir
        // ayuda y cancelar es una acción secundaria y neutra.
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        assertTrue(a.helpButtonIsProminentForTests());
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
