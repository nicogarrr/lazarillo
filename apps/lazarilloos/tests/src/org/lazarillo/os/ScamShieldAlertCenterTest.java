package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.alerts.AlertCenter;

import java.util.List;

/**
 * D3 (auditoría 9-dic): los avisos del escudo llevan el NOMBRE del mayor
 * del provisionamiento USB, nunca "persona sin identificar (tag movil)".
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class ScamShieldAlertCenterTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AlertCenter.resetForTests();
        LazarilloStore.setAlertWebhook(c, "", "", "");
    }

    @After
    public void tearDown() {
        AlertCenter.resetForTests();
    }

    @Test
    public void avisoLlevaNombreDelProvisionamiento() {
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "palabra");
        long t = System.currentTimeMillis() / 1000L;
        ScamShieldCore.reportar(c, ScamShieldCore.T_SMS);
        List<org.lazarillo.os.alerts.AlertEngine.Message> msgs =
                AlertCenter.outbox(c).messages;
        assertEquals(1, msgs.size());
        assertTrue(msgs.get(0).texto.contains("Carmen"));
        assertTrue(!msgs.get(0).texto.contains("persona sin identificar"));
    }

    @Test
    public void provisionarDespuesDeCrearElMotorReaplicaNombre() {
        // D3-2: el motor nace ANTES del provisionamiento (aviso prematuro) y
        // setElderProfile re-aplica tag y nombre al motor ya creado.
        AlertCenter.engine(c); // motor creado sin perfil
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "palabra");
        ScamShieldCore.reportar(c, ScamShieldCore.T_APP);
        List<org.lazarillo.os.alerts.AlertEngine.Message> msgs =
                AlertCenter.outbox(c).messages;
        assertEquals(1, msgs.size());
        assertTrue(msgs.get(0).texto.contains("Carmen"));
        assertTrue(!msgs.get(0).texto.contains("persona sin identificar"));
    }

    @Test
    public void sinProvisionarElTextoSigueSiendoLegible() {
        LazarilloStore.setElderProfile(c, "", "", "");
        long t = System.currentTimeMillis() / 1000L;
        ScamShieldCore.reportar(c, ScamShieldCore.T_LLAMADA);
        assertEquals(1, AlertCenter.outbox(c).messages.size());
        // Sin perfil el tag de reserva es "movil" y el motor usa su texto de
        // persona sin identificar; el aviso llega igualmente a familia-1.
    }
}
