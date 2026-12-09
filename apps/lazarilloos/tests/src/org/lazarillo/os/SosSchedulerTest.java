package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;

import android.app.AlarmManager;
import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlarmManager;

/**
 * P0 (9 dic 2026): el SOS debe dispararse aunque SosActivity ya no esté en
 * pantalla. La alarma exacta se persiste y se puede cancelar al decidir.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class SosSchedulerTest {

    private Context c;
    private AlarmManager am;
    private ShadowAlarmManager shadow;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        shadow = Shadows.shadowOf(am);
        SosScheduler.cancel(c);
        LazarilloStore.setSosTriggered(c, false);
    }

    @After
    public void tearDown() {
        SosScheduler.cancel(c);
        LazarilloStore.setSosTriggered(c, false);
    }

    @Test
    public void programaYPersisteElDeadline() {
        long at = System.currentTimeMillis() + 30_000L;
        SosScheduler.schedule(c, at);
        assertEquals(at, LazarilloStore.sosDeadlineWallMs(c));
        assertEquals(at, SosScheduler.deadlineWallMs(c));
        assertNotNull("hay una alarma armada", shadow.getNextScheduledAlarm());
    }

    @Test
    public void cancelarQuitaAlarmaYDeadline() {
        SosScheduler.schedule(c, System.currentTimeMillis() + 30_000L);
        SosScheduler.cancel(c);
        assertEquals(0L, LazarilloStore.sosDeadlineWallMs(c));
        assertNull("no queda alarma", shadow.getNextScheduledAlarm());
    }

    @Test
    public void rearmaElPendienteTrasReinicio() {
        long at = System.currentTimeMillis() + 20_000L;
        LazarilloStore.setSosDeadlineWallMs(c, at);
        SosScheduler.rescheduleIfPending(c);
        assertNotNull(shadow.getNextScheduledAlarm());
        assertEquals(at, LazarilloStore.sosDeadlineWallMs(c));
    }
}
