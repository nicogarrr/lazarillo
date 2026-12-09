package org.abueloos.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.widget.Button;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowSystemClock;

import org.abueloos.os.alerts.AlertCenter;

import java.time.Duration;

/**
 * Cancelar el aviso tras NECESITO AYUDA: decisión pura (SosCancelCore) y
 * cableado en SosActivity. Un toque suelto nunca cancela; tras una llamada real
 * el aviso no se puede cancelar durante 45 s; antes de pedir ayuda no hay botón.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class SosCancelTest {

    @Before
    public void reset() {
        AlertCenter.resetForTests();
    }

    // ---- decisión pura ------------------------------------------------------
    @Test
    public void primerToquePideConfirmacionYSegundoCancela() {
        long t = 100_000L;
        assertEquals(SosCancelCore.Decision.PEDIR_CONFIRMACION,
                SosCancelCore.onCancelTap(t, SosCancelCore.NONE, SosCancelCore.NONE));
        assertEquals(SosCancelCore.Decision.CANCELAR,
                SosCancelCore.onCancelTap(t + 2_000, SosCancelCore.NONE, t));
    }

    @Test
    public void confirmacionCaducaYPideDeNuevo() {
        long t = 100_000L;
        assertEquals(SosCancelCore.Decision.PEDIR_CONFIRMACION,
                SosCancelCore.onCancelTap(t + SosCancelCore.CONFIRM_WINDOW_MS + 1, SosCancelCore.NONE, t));
        // justo en el borde de la ventana todavía vale
        assertEquals(SosCancelCore.Decision.CANCELAR,
                SosCancelCore.onCancelTap(t + SosCancelCore.CONFIRM_WINDOW_MS, SosCancelCore.NONE, t));
    }

    @Test
    public void llamadaRecienteBloqueaHastaCumplirseElMargen() {
        long call = 50_000L;
        long first = 51_000L;
        assertEquals(SosCancelCore.Decision.BLOQUEADA_POR_LLAMADA,
                SosCancelCore.onCancelTap(call + 1_000, call, first));
        assertEquals(SosCancelCore.Decision.BLOQUEADA_POR_LLAMADA,
                SosCancelCore.onCancelTap(call + SosCancelCore.CALL_GUARD_MS - 1, call, first));
        // cumplido el margen ya no bloquea (y con el primer toque viejo pide de nuevo)
        assertEquals(SosCancelCore.Decision.PEDIR_CONFIRMACION,
                SosCancelCore.onCancelTap(call + SosCancelCore.CALL_GUARD_MS, call, first));
    }

    @Test
    public void monoQueRetrocedeNuncaCancela() {
        assertEquals(SosCancelCore.Decision.PEDIR_CONFIRMACION,
                SosCancelCore.onCancelTap(1_000L, SosCancelCore.NONE, 90_000L));
    }

    // ---- cableado en la pantalla -------------------------------------------
    @Test
    public void sinPedirAyudaNoHayBotonDeCancelar() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        assertFalse(a.cancelVisibleForTests());
    }

    @Test
    public void dobleToqueCancelaYUnoSueltoNo() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        click(a, "NECESITO AYUDA");
        assertTrue(a.cancelVisibleForTests());
        assertEquals(1, AlertCenter.engine(a).abiertas().size());

        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        assertEquals("un toque suelto no cancela", 1, AlertCenter.engine(a).abiertas().size());
        assertTrue(a.statusTextForTests().contains("Toca otra vez"));

        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue("el segundo toque cancela", AlertCenter.engine(a).abiertas().isEmpty());
        assertFalse(a.cancelVisibleForTests());
        assertTrue(a.statusTextForTests().contains("cancelado"));
        // sigue siendo honesto: nada de promesas de aviso
        assertTrue(a.statusTextForTests().contains("PRUEBA"));
        assertTrue(a.callButtonsVisibleForTests());
    }

    @Test
    public void tras_una_llamada_real_el_aviso_no_se_puede_cancelar() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        click(a, "NECESITO AYUDA");
        click(a, "LLAMAR A MI FAMILIA"); // sin contactos: igualmente marca el instante de llamada
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        assertEquals("el aviso sigue", 1, AlertCenter.engine(a).abiertas().size());
        assertTrue(a.statusTextForTests().contains("el aviso sigue"));

        // pasado el margen de 45 s ya se puede cancelar con doble toque
        ShadowSystemClock.advanceBy(Duration.ofSeconds(46));
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue(AlertCenter.engine(a).abiertas().isEmpty());
    }

    private static void click(SosActivity a, String text) {
        walk(a.getWindow().getDecorView(), text);
    }

    private static void walk(android.view.View v, String text) {
        if (v instanceof Button && text.equals(((Button) v).getText().toString())
                && v.getVisibility() == android.view.View.VISIBLE) {
            v.performClick();
            return;
        }
        if (v instanceof android.view.ViewGroup) {
            android.view.ViewGroup g = (android.view.ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) walk(g.getChildAt(i), text);
        }
    }
}
