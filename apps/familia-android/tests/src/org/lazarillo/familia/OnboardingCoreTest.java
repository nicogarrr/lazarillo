package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Primeros pasos de la familia: un solo siguiente paso, en orden, y los
 * mayores de ejemplo no completan el alta.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class OnboardingCoreTest {

    @Test
    public void sinNubeElPrimerPasoEsConectarla() {
        assertEquals(OnboardingCore.Step.CONECTAR_NUBE,
                OnboardingCore.next(false, false, 0));
        // Ni cuenta ni mayores saltan el paso de la nube.
        assertEquals(OnboardingCore.Step.CONECTAR_NUBE,
                OnboardingCore.next(false, true, 2));
        assertTrue(OnboardingCore.opensCloudSettings(OnboardingCore.Step.CONECTAR_NUBE));
    }

    @Test
    public void conNubeSinCuentaTocaCuentaYFamilia() {
        assertEquals(OnboardingCore.Step.CUENTA_Y_FAMILIA,
                OnboardingCore.next(true, false, 0));
        assertFalse(OnboardingCore.opensCloudSettings(OnboardingCore.Step.CUENTA_Y_FAMILIA));
    }

    @Test
    public void conCuentaSinMayorRealTocaElAlta() {
        assertEquals(OnboardingCore.Step.DAR_DE_ALTA_MAYOR,
                OnboardingCore.next(true, true, 0));
    }

    @Test
    public void conMayorRealEstaListo() {
        assertEquals(OnboardingCore.Step.LISTO, OnboardingCore.next(true, true, 1));
        assertEquals(3, OnboardingCore.completed(OnboardingCore.Step.LISTO));
    }

    @Test
    public void progresoYTextosExistenParaCadaPaso() {
        assertEquals(0, OnboardingCore.completed(OnboardingCore.Step.CONECTAR_NUBE));
        assertEquals(1, OnboardingCore.completed(OnboardingCore.Step.CUENTA_Y_FAMILIA));
        assertEquals(2, OnboardingCore.completed(OnboardingCore.Step.DAR_DE_ALTA_MAYOR));
        for (OnboardingCore.Step s : OnboardingCore.Step.values()) {
            assertFalse(OnboardingCore.title(s).isEmpty());
            assertFalse(OnboardingCore.body(s).isEmpty());
            assertFalse(OnboardingCore.actionLabel(s).isEmpty());
        }
    }
}
