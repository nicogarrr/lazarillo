package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.content.Intent;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.alerts.AlertCenter;

/**
 * P0 (9 dic 2026): SosAlarmReceiver procesa el SOS sin la activity. El test
 * llama al receptor directamente (es no exportado) con el deadline vencido.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class SosAlarmReceiverTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AlertCenter.resetForTests();
        c.getSharedPreferences("lazarillo_os_v2", Context.MODE_PRIVATE).edit().clear().commit();
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "");
        LazarilloStore.setAlertWebhook(c, "", "", "");
        LazarilloStore.setSosTriggered(c, false);
        LazarilloStore.setSosDeadlineWallMs(c, 0L);
    }

    @After
    public void tearDown() {
        SosScheduler.cancel(c);
        LazarilloStore.setSosTriggered(c, false);
        AlertCenter.resetForTests();
    }

    private static Intent deadlineIntent() {
        return new Intent(SosScheduler.ACTION_SOS_DEADLINE);
    }

    @Test
    public void deadlineVencidoAbreElSosSinLaPantalla() {
        LazarilloStore.setSosDeadlineWallMs(c, System.currentTimeMillis() - 1000L);

        new SosAlarmReceiver().onReceive(c, deadlineIntent());

        assertEquals(0L, LazarilloStore.sosDeadlineWallMs(c));
        assertTrue("el receptor deja el estado disparado", LazarilloStore.sosTriggered(c));
        assertEquals(1, AlertCenter.engine(c).abiertas().size());
        assertEquals("sos", AlertCenter.engine(c).abiertas().get(0).regla);
        assertFalse("el aviso queda encolado para la familia", AlertCenter.snapshotMessages(c).isEmpty());
    }

    @Test
    public void sinDeadlinePendienteNoHaceNada() {
        new SosAlarmReceiver().onReceive(c, deadlineIntent());
        assertFalse(LazarilloStore.sosTriggered(c));
        assertTrue(AlertCenter.engine(c).abiertas().isEmpty());
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());
    }

    @Test
    public void disparoAnticipadoNoAdelantaElSos() {
        LazarilloStore.setSosDeadlineWallMs(c, System.currentTimeMillis() + 20_000L);
        new SosAlarmReceiver().onReceive(c, deadlineIntent());
        assertFalse(LazarilloStore.sosTriggered(c));
        assertTrue(AlertCenter.engine(c).abiertas().isEmpty());
        assertTrue("el deadline sigue pendiente",
                LazarilloStore.sosDeadlineWallMs(c) > System.currentTimeMillis());
    }
}
