package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.AlarmManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.SystemClock;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlarmManager;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Sondeo de avisos con la app cerrada (segunda pasada de revisión): alarma
 * periódica + receiver de arranque, y línea base de avisos persistida para que
 * un proceso nuevo sí notifique lo que llegó con la app cerrada.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AlertsPollTest {

    @Test
    public void cadenciaYTopeFijados() {
        // Si alguien los cambia, este test obliga a decidirlo a propósito.
        assertEquals(300_000L, AlertsPollScheduler.INTERVAL_MS);
        assertEquals(200, AlertsCore.MAX_KNOWN_KEYS);
        assertEquals("org.lazarillo.familia.action.POLL_ALERTS", AlertsPollReceiver.ACTION_POLL);
    }

    @Test
    public void lineaBaseRoundTripConTopeYOrden() {
        List<String> keys = new ArrayList<>();
        for (int i = 0; i < 250; i++) keys.add("carmen|A-" + i);
        String json = AlertsCore.encodeBaseline(keys, true);
        AlertsCore.Baseline b = AlertsCore.decodeBaseline(json);
        assertTrue(b.loaded);
        assertEquals("se recuerdan como mucho MAX_KNOWN_KEYS",
                AlertsCore.MAX_KNOWN_KEYS, b.keysRecentFirst.size());
        assertEquals("las más recientes primero", "carmen|A-0", b.keysRecentFirst.get(0));
        assertEquals("carmen|A-199",
                b.keysRecentFirst.get(b.keysRecentFirst.size() - 1));
    }

    @Test
    public void lineaBaseRotaNoCargaNiLanza() {
        assertFalse(AlertsCore.decodeBaseline(null).loaded);
        assertFalse(AlertsCore.decodeBaseline("").loaded);
        assertFalse(AlertsCore.decodeBaseline("no es json").loaded);
        assertFalse(AlertsCore.decodeBaseline("{}").loaded);
        AlertsCore.Baseline vacia =
                AlertsCore.decodeBaseline(AlertsCore.encodeBaseline(Collections.emptyList(), false));
        assertFalse(vacia.loaded);
        assertTrue(vacia.keysRecentFirst.isEmpty());
    }

    @Test
    public void armaUnaSolaAlarmaDeDespertarYLaCancela() {
        Context c = RuntimeEnvironment.getApplication();
        ShadowAlarmManager am = shadowOf((AlarmManager) c.getSystemService(Context.ALARM_SERVICE));
        AlertsPollScheduler.cancel(c); // por si otro test la armó
        AlertsPollScheduler.scheduleNext(c);
        assertEquals(1, am.getScheduledAlarms().size());
        ShadowAlarmManager.ScheduledAlarm a = am.getScheduledAlarms().get(0);
        assertEquals("despierta el móvil", AlarmManager.ELAPSED_REALTIME_WAKEUP, a.type);
        long now = SystemClock.elapsedRealtime();
        assertTrue("dispara dentro del intervalo",
                a.triggerAtTime > now && a.triggerAtTime <= now + AlertsPollScheduler.INTERVAL_MS + 1_000);
        AlertsPollScheduler.scheduleNext(c);
        assertEquals("rearmar es idempotente: nunca dos alarmas", 1, am.getScheduledAlarms().size());
        AlertsPollScheduler.cancel(c);
        assertEquals(0, am.getScheduledAlarms().size());
    }

    @Test
    public void receiverRegistradoParaAlarmaYArranque() {
        Context c = RuntimeEnvironment.getApplication();
        PackageManager pm = c.getPackageManager();
        Intent poll = new Intent(AlertsPollReceiver.ACTION_POLL).setPackage(c.getPackageName());
        assertFalse("la alarma tiene receiver en el manifest",
                pm.queryBroadcastReceivers(poll, 0).isEmpty());
        Intent boot = new Intent(Intent.ACTION_BOOT_COMPLETED).setPackage(c.getPackageName());
        assertFalse("tras reiniciar también rearma",
                pm.queryBroadcastReceivers(boot, 0).isEmpty());
    }

    @Test
    public void sinNubeNoArmaCadena() {
        Context c = RuntimeEnvironment.getApplication();
        ShadowAlarmManager am = shadowOf((AlarmManager) c.getSystemService(Context.ALARM_SERVICE));
        AlertsPollScheduler.cancel(c);
        new AlertsPollReceiver().onReceive(c, new Intent(AlertsPollReceiver.ACTION_POLL));
        assertEquals("sin nube no hay nada que sondear", 0, am.getScheduledAlarms().size());
    }
}
