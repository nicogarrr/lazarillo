package org.lazarillo.os.band;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.LazarilloStore;

/**
 * P1 (9 dic 2026): la pulsera estaba "muerta" porque nadie arrancaba
 * BleBandBridge. BandManager selecciona: sin MAC no-op, con MAC+permisos
 * arranca. Sin hardware real no se prueba el enlace; sí la selección/no-op.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class BandManagerTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        BandManager.resetForTests();
        LazarilloStore.setBandMac(c, "");
    }

    @After
    public void tearDown() {
        BandManager.resetForTests();
        LazarilloStore.setBandMac(c, "");
    }

    @Test
    public void seleccionSoloConMacYPermisos() {
        assertFalse(BandManager.debeArrancar("", true));
        assertFalse(BandManager.debeArrancar("  ", true));
        assertFalse(BandManager.debeArrancar("AA:BB:CC:DD:EE:FF", false));
        assertTrue(BandManager.debeArrancar("AA:BB:CC:DD:EE:FF", true));
    }

    @Test
    public void sinMacNoArrancaNada() {
        BandManager.ensureStarted(c, (ctx, mac) -> {
            fail("sin band_mac no debe crear el puente BLE");
            return null;
        });
        assertEquals(BandManager.ESTADO_NO_CONFIGURADA, BandManager.estado(c));
    }

    @Test
    public void conMacSinPermisosQuedaInactivaSinCrearPuente() {
        LazarilloStore.setBandMac(c, "AA:BB:CC:DD:EE:FF");
        if (BandManager.hasBlePermissions(c)) return; // el entorno concedió BLE
        BandManager.ensureStarted(c, (ctx, mac) -> {
            fail("sin permisos BLE no debe crear el puente");
            return null;
        });
        assertEquals(BandManager.ESTADO_SIN_PERMISO, BandManager.estado(c));
    }
}
