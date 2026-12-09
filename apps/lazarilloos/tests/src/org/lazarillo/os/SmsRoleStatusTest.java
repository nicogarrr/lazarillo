package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * P1 (9 dic 2026): estado honesto del rol SMS. La app no promete filtrar
 * todos los SMS: sin el rol, Android puede no entregárselos.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class SmsRoleStatusTest {

    @Test
    public void textosDicenConcedidoONoYElLimiteReal() {
        String si = SmsRoleStatus.textoHonesto(true);
        String no = SmsRoleStatus.textoHonesto(false);
        assertTrue(si.contains("concedido"));
        assertFalse(si.contains("no concedido"));
        assertTrue(no.contains("no concedido"));
        assertTrue(si.contains("no está garantizado"));
        assertTrue(no.contains("no está garantizado"));
    }

    @Test
    public void consultaElRolSinLanzar() {
        Context c = ApplicationProvider.getApplicationContext();
        assertNotNull(SmsRoleStatus.estado(c));
        // En Robolectric (sin concesión explícita) el rol no está concedido.
        assertFalse(SmsRoleStatus.isHeld(c));
    }
}
