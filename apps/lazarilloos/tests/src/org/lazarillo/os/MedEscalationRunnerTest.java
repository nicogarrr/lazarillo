package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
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

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Collections;
import java.util.Date;
import java.util.Locale;

/**
 * Cableado extremo a extremo del escalado de medicinas (027): el tick del
 * servicio ejecuta MedEscalation tras el flag de familia (apagado por
 * defecto) y el aviso a la familia sale por el motor de avisos existente,
 * una sola vez por toma. Sin red: la subida a la nube no se configura.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MedEscalationRunnerTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AlertCenter.resetForTests();
        c.getSharedPreferences("lazarillo_os_v2", Context.MODE_PRIVATE).edit().clear().commit();
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "");
        LazarilloStore.setAlertWebhook(c, "", "", "");
    }

    @After
    public void tearDown() {
        AlertCenter.resetForTests();
    }

    /** Una toma de hoy a las 09:00 con la ventana dada, sin confirmar. */
    private LazarilloStore.ReminderItem dose(int windowMin) {
        return dose(windowMin, "", false);
    }

    private LazarilloStore.ReminderItem dose(int windowMin, String confirmedDate,
                                             boolean fasting) {
        return dose("r1", windowMin, confirmedDate, fasting);
    }

    private LazarilloStore.ReminderItem dose(String id, int windowMin, String confirmedDate,
                                             boolean fasting) {
        LazarilloStore.ReminderItem r = new LazarilloStore.ReminderItem(
                id, "09:00", "Pastilla de la tensión", "", "", fasting, confirmedDate,
                "", LazarilloStore.KIND_MEDICATION, "family", "", windowMin);
        LazarilloStore.saveReminders(c, Collections.singletonList(r));
        return r;
    }

    /** Hoy a la hora dada (HH:mm) en epoch ms. */
    private static long todayAt(String hm) {
        String[] p = hm.split(":");
        Calendar cal = Calendar.getInstance();
        cal.set(Calendar.HOUR_OF_DAY, Integer.parseInt(p[0]));
        cal.set(Calendar.MINUTE, Integer.parseInt(p[1]));
        cal.set(Calendar.SECOND, 0);
        cal.set(Calendar.MILLISECOND, 0);
        return cal.getTimeInMillis();
    }

    private static String todayIso() {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
    }

    @Test
    public void flagApagadoNoHaceNada() {
        dose(60);
        assertFalse(LazarilloStore.medEscalationEnabled(c));
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("10:30")));
        assertTrue(AlertCenter.engine(c).abiertas().isEmpty());
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());
    }

    @Test
    public void reavisaALos30YAvisaALaFamiliaALaVentanaUnaSolaVez() {
        LazarilloStore.setMedEscalationEnabled(c, true);
        dose(60);
        // 09:29: aún nada. 09:30: reaviso en el móvil (etapa 1, sin aviso).
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("09:29")));
        assertEquals(1, MedEscalationRunner.tick(c, todayAt("09:30")));
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());
        // Otro tick en la ventana de reaviso no repite la pantalla.
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("09:45")));
        // 10:00: aviso a la familia por el motor existente.
        assertEquals(1, MedEscalationRunner.tick(c, todayAt("10:00")));
        assertEquals(1, AlertCenter.engine(c).abiertas().size());
        assertEquals(1, AlertCenter.snapshotMessages(c).size());
        assertTrue(AlertCenter.snapshotMessages(c).get(0).texto
                .contains("no ha confirmado su medicina"));
        // Ticks posteriores no duplican el aviso de esta toma.
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("10:30")));
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("12:00")));
        assertEquals(1, AlertCenter.snapshotMessages(c).size());
    }

    @Test
    public void ventana120NoAvisaALos60() {
        LazarilloStore.setMedEscalationEnabled(c, true);
        dose(120);
        assertEquals(1, MedEscalationRunner.tick(c, todayAt("09:30"))); // reaviso
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("10:00"))); // 60: aún no
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());
        assertEquals(1, MedEscalationRunner.tick(c, todayAt("11:00"))); // 120: familia
        assertEquals(1, AlertCenter.snapshotMessages(c).size());
    }

    @Test
    public void confirmadaNuncaEscalaYConfirmarTardeCierra() {
        LazarilloStore.setMedEscalationEnabled(c, true);
        dose(60, todayIso(), false);
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("10:30")));
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());

        // Sin confirmar escala; al confirmar tarde, el mismo aviso se cierra.
        LazarilloStore.ReminderItem r = dose("r2", 60, "", false);
        assertEquals(1, MedEscalationRunner.tick(c, todayAt("10:00")));
        LazarilloStore.markReminderConfirmed(c, r.id, todayIso());
        MedEscalationRunner.onConfirmed(c, r);
        assertTrue(AlertCenter.engine(c).abiertas().isEmpty());
        assertEquals(2, AlertCenter.snapshotMessages(c).size());
        assertEquals("resolver", AlertCenter.snapshotMessages(c).get(1).accion);
    }

    @Test
    public void ayunasYAlarmasNoEscalan() {
        LazarilloStore.setMedEscalationEnabled(c, true);
        dose(30, "", true);
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("10:30")));
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());
    }

    @Test
    public void demasiadoTardeNoEscalaDeMadrugada() {
        LazarilloStore.setMedEscalationEnabled(c, true);
        dose(60);
        // El móvil estuvo apagado hasta las 16:00 (7 h después): no se
        // asusta a la familia con una toma caducada.
        assertEquals(0, MedEscalationRunner.tick(c, todayAt("16:00")));
        assertTrue(AlertCenter.snapshotMessages(c).isEmpty());
    }

    @Test
    public void cleanLabelAcotaYTapaLenguajeClinico() {
        assertEquals("Medicina", MedEscalationRunner.cleanLabel(""));
        assertEquals("la pastilla azul",
                MedEscalationRunner.cleanLabel("la pastilla azul"));
        assertFalse(MedEscalationRunner.cleanLabel("pastilla del paciente")
                .toLowerCase(Locale.ROOT).contains("paciente"));
    }
}
