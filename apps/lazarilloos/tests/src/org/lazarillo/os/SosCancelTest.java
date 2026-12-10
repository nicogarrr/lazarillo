package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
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
import org.robolectric.shadows.ShadowSystemClock;

import org.lazarillo.os.alerts.AlertCenter;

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
        Context app = ApplicationProvider.getApplicationContext();
        LazarilloStore.setAlertWebhook(app, "", "", "");
        LazarilloStore.setSosTriggered(app, false);
        SosScheduler.cancel(app);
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

        ShadowSystemClock.advanceBy(Duration.ofMillis(1_000));
        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue("el segundo toque cancela", AlertCenter.engine(a).abiertas().isEmpty());
        assertFalse(a.cancelVisibleForTests());
        assertTrue(a.statusTextForTests().contains("cancelado"));
        assertFalse("el copy no afirma más que el motor", a.statusTextForTests().contains("error"));
        assertTrue(a.statusTextForTests().contains("resuelto"));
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
        ShadowSystemClock.advanceBy(Duration.ofMillis(1_000));
        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue(AlertCenter.engine(a).abiertas().isEmpty());
    }

    @Test
    public void valoresFijadosDeLasSalvaguardas() {
        // Si alguien los cambia, este test obliga a decidirlo a propósito.
        assertEquals(45_000L, SosCancelCore.CALL_GUARD_MS);
        assertEquals(5_000L, SosCancelCore.CONFIRM_WINDOW_MS);
        assertEquals(800L, SosCancelCore.MIN_TAP_GAP_MS);
    }

    @Test
    public void dosToquesCasiSimultaneosNoCancelan() {
        long t = 100_000L;
        assertEquals(SosCancelCore.Decision.IGNORAR_REBOTE,
                SosCancelCore.onCancelTap(t + 50, SosCancelCore.NONE, t));
        assertEquals(SosCancelCore.Decision.IGNORAR_REBOTE,
                SosCancelCore.onCancelTap(t + SosCancelCore.MIN_TAP_GAP_MS - 1, SosCancelCore.NONE, t));
        assertEquals(SosCancelCore.Decision.CANCELAR,
                SosCancelCore.onCancelTap(t + SosCancelCore.MIN_TAP_GAP_MS, SosCancelCore.NONE, t));
    }

    @Test
    public void rebotesEnLaPantallaNoCancelanElAviso() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        click(a, "NECESITO AYUDA");
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        click(a, "TOCA OTRA VEZ PARA CANCELAR"); // al instante: rebote
        assertEquals("un temblor no cancela una emergencia", 1, AlertCenter.engine(a).abiertas().size());
        assertTrue(a.cancelVisibleForTests());
    }

    @Test
    public void tras_cancelar_se_puede_volver_a_pedir_ayuda() {
        SosActivity a = Robolectric.buildActivity(SosActivity.class).setup().get();
        click(a, "NECESITO AYUDA");
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        ShadowSystemClock.advanceBy(Duration.ofMillis(1_000));
        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue(AlertCenter.engine(a).abiertas().isEmpty());
        assertTrue("vuelve el botón de ayuda", a.helpButtonVisibleForTests());
        click(a, "NECESITO AYUDA");
        assertEquals("segunda petición abre aviso", 1, AlertCenter.engine(a).abiertas().size());
        assertTrue(a.cancelVisibleForTests());
    }

    @Test
    public void volver_a_la_pantalla_tras_cancelar_no_pide_ayuda_sola() {
        org.robolectric.android.controller.ActivityController<SosActivity> ctl =
                Robolectric.buildActivity(SosActivity.class).setup();
        SosActivity a = ctl.get();
        click(a, "NECESITO AYUDA");
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        ShadowSystemClock.advanceBy(Duration.ofMillis(1_000));
        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        ctl.pause();
        ShadowSystemClock.advanceBy(Duration.ofSeconds(60)); // pasa de largo el plazo original
        ctl.resume();
        org.robolectric.shadows.ShadowLooper.idleMainLooper(2, java.util.concurrent.TimeUnit.SECONDS);
        assertTrue("sin pulsar nada no se reabre el aviso", AlertCenter.engine(a).abiertas().isEmpty());
    }

    @Test
    public void recrear_la_pantalla_conserva_ayuda_pedida_y_llamada() {
        org.robolectric.android.controller.ActivityController<SosActivity> ctl =
                Robolectric.buildActivity(SosActivity.class).setup();
        SosActivity a = ctl.get();
        click(a, "NECESITO AYUDA");
        click(a, "LLAMAR A MI FAMILIA");
        android.os.Bundle saved = new android.os.Bundle();
        ctl.saveInstanceState(saved);
        ctl.pause().stop().destroy();
        SosActivity b = Robolectric.buildActivity(SosActivity.class).create(saved).start().resume().visible().get();
        assertTrue("sigue pudiendo cancelar", b.cancelVisibleForTests());
        assertFalse("no vuelve el botón de ayuda", b.helpButtonVisibleForTests());
        click(b, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        ShadowSystemClock.advanceBy(Duration.ofMillis(1_000));
        click(b, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue("la llamada de antes sigue bloqueando tras recrear (45 s)",
                b.statusTextForTests().contains("el aviso sigue"));
    }

    @Test
    public void recrear_tras_cancelar_no_reabre_el_aviso() {
        // F3c (crítico del auditor): Android puede recrear la pantalla (giro,
        // memoria). Sin persistir afterCancel, la nueva instancia armaba el
        // ticker con 30 s nuevos y el aviso se REABRÍA solo.
        org.robolectric.android.controller.ActivityController<SosActivity> ctl =
                Robolectric.buildActivity(SosActivity.class).setup();
        SosActivity a = ctl.get();
        click(a, "NECESITO AYUDA");
        click(a, "ME EQUIVOQUÉ: CANCELAR EL AVISO");
        ShadowSystemClock.advanceBy(Duration.ofMillis(1_000));
        click(a, "TOCA OTRA VEZ PARA CANCELAR");
        assertTrue(AlertCenter.engine(a).abiertas().isEmpty());

        android.os.Bundle saved = new android.os.Bundle();
        ctl.saveInstanceState(saved);
        ctl.pause().stop().destroy();
        SosActivity b = Robolectric.buildActivity(SosActivity.class)
                .create(saved).start().resume().visible().get();

        ShadowSystemClock.advanceBy(Duration.ofSeconds(60)); // sobra para un plazo rearmado
        org.robolectric.shadows.ShadowLooper.idleMainLooper(2, java.util.concurrent.TimeUnit.SECONDS);
        assertTrue("recrear tras cancelar NUNCA reabre el aviso solo",
                AlertCenter.engine(b).abiertas().isEmpty());
        assertTrue("pedir ayuda otra vez es con el botón", b.helpButtonVisibleForTests());
        assertTrue("ESTOY BIEN vuelve como salida clara", b.fineButtonVisibleForTests());
        assertFalse("el botón de cancelar no reaparece", b.cancelVisibleForTests());
        assertTrue(b.statusTextForTests().contains("cancelado"));
        assertTrue("el copy sigue siendo honesto", b.statusTextForTests().contains("PRUEBA"));
        // y pedir ayuda a propósito sigue funcionando tras recrear
        click(b, "NECESITO AYUDA");
        assertEquals(1, AlertCenter.engine(b).abiertas().size());
        assertTrue(b.cancelVisibleForTests());
    }

    @Test
    public void recrear_tras_estoy_bien_no_reabre_el_aviso() {
        // El mismo hueco por la otra puerta: tras ESTOY BIEN, una recreación
        // no puede rearmar la cuenta atrás.
        org.robolectric.android.controller.ActivityController<SosActivity> ctl =
                Robolectric.buildActivity(SosActivity.class).setup();
        SosActivity a = ctl.get();
        click(a, "ESTOY BIEN");
        assertTrue(a.statusTextForTests().contains("Perfecto"));

        android.os.Bundle saved = new android.os.Bundle();
        ctl.saveInstanceState(saved);
        ctl.pause().stop().destroy();
        SosActivity b = Robolectric.buildActivity(SosActivity.class)
                .create(saved).start().resume().visible().get();

        ShadowSystemClock.advanceBy(Duration.ofSeconds(60));
        org.robolectric.shadows.ShadowLooper.idleMainLooper(2, java.util.concurrent.TimeUnit.SECONDS);
        assertTrue("recrear tras ESTOY BIEN NUNCA reabre el aviso solo",
                AlertCenter.engine(b).abiertas().isEmpty());
        assertTrue(b.statusTextForTests().contains("Perfecto"));
    }

    @Test
    public void recrear_mientras_cuenta_no_regala_otros_30s() {
        // F3c (c): la cuenta atrás sobrevive a la recreación; no reinicia.
        org.robolectric.android.controller.ActivityController<SosActivity> ctl =
                Robolectric.buildActivity(SosActivity.class).setup();
        SosActivity a = ctl.get();
        ShadowSystemClock.advanceBy(Duration.ofSeconds(20)); // quedan ~10 s

        android.os.Bundle saved = new android.os.Bundle();
        ctl.saveInstanceState(saved);
        ctl.pause().stop().destroy();
        SosActivity b = Robolectric.buildActivity(SosActivity.class)
                .create(saved).start().resume().visible().get();
        assertFalse("todavía no ha pedido ayuda", b.statusTextForTests().contains("Anotado"));

        ShadowSystemClock.advanceBy(Duration.ofSeconds(11)); // 20 + 11 = 31 s totales
        org.robolectric.shadows.ShadowLooper.idleMainLooper(2, java.util.concurrent.TimeUnit.SECONDS);
        assertTrue("la cuenta siguió donde estaba: a los 31 s pide ayuda",
                b.statusTextForTests().contains("Anotado"));
        assertTrue(b.cancelVisibleForTests());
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
