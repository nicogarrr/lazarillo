package org.lazarillo.os;

import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertNotNull;

import android.app.Application;
import android.content.Context;
import android.content.Intent;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;

/**
 * Despertador de la mayor: con el modo mantenimiento activo (el técnico de la
 * familia está usando el móvil) la alarma personal no abre ReminderActivity ni
 * tapa la pantalla; se salta la de hoy y suena mañana. Sin mantenimiento, abre.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class ElderAlarmGuardTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        LazarilloStore.setElderProfile(c, "carmen", "Carmen", "");
        LazarilloStore.setMaintenanceMinutes(c, 0);
    }

    private void fire(String id) {
        Intent i = new Intent(MedicationAlarmReceiver.ACTION_MEDICATION_ALARM);
        i.putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, id);
        new MedicationAlarmReceiver().onReceive(c, i);
    }

    private Intent nextStarted() {
        Application app = (Application) ApplicationProvider.getApplicationContext();
        return Shadows.shadowOf(app).getNextStartedActivity();
    }

    @Test
    public void alarmaPersonalConMantenimientoNoAbreReminderActivity() {
        LazarilloStore.ReminderItem r = LazarilloStore.addElderAlarm(c, "08:00", "Despertar");
        assertNotNull(r);
        LazarilloStore.setMaintenanceMinutes(c, 30);
        fire(r.id);
        assertNull(nextStarted());
    }

    @Test
    public void alarmaPersonalSinMantenimientoAbreReminderActivity() {
        LazarilloStore.ReminderItem r = LazarilloStore.addElderAlarm(c, "08:00", "Despertar");
        assertNotNull(r);
        fire(r.id);
        Intent started = nextStarted();
        assertNotNull(started);
        org.junit.Assert.assertEquals(ReminderActivity.class.getName(),
                started.getComponent().getClassName());
    }
}
