package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.media.AudioManager;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Llamada-alarma (C, capturas de X 9 dic 2026): una llamada de un contacto de
 * confianza rompe el silencio (zona iglesia/clínica o modo quiet de 1 h) y
 * suena como alarma; un desconocido NUNCA lo rompe. La marca lleva margen de
 * ~45 s: Telecom tarda en poner el modo RINGTONE tras el screening, y sin ese
 * margen la guardia devolvería el móvil a vibración antes del primer timbre
 * (auditoría 9 dic, medido).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class LlamadaAlarmaTest {

    private Context c;
    private AudioManager audio;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        audio = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        LazarilloStore.setLlamadaAlarma(c, 0);
        LazarilloStore.setTemporaryQuietMinutes(c, 0);
        LazarilloStore.setInChurchGeofence(c, false, "");
        audio.setMode(AudioManager.MODE_NORMAL);
    }

    // ---- decisión pura ----

    @Test
    public void confianzaConSilencioRompe() {
        assertTrue(LlamadaAlarmaCore.debeRomperSilencio(true, true));
    }

    @Test
    public void confianzaSinSilencioNoHaceNada() {
        // Ya suena al máximo por enforceSafeState: no hay nada que romper.
        assertFalse(LlamadaAlarmaCore.debeRomperSilencio(true, false));
    }

    @Test
    public void desconocidoNuncaRompeElSilencio() {
        // Sería un altavoz gratis para el estafador en plena iglesia.
        assertFalse(LlamadaAlarmaCore.debeRomperSilencio(false, true));
        assertFalse(LlamadaAlarmaCore.debeRomperSilencio(false, false));
    }

    @Test
    public void alTerminarSeRestauraElModoQueToque() {
        assertTrue(LlamadaAlarmaCore.restaurarSilencio(true));
        assertFalse(LlamadaAlarmaCore.restaurarSilencio(false));
    }

    // ---- guardia del servicio (Robolectric) ----

    @Test
    public void marcaRecienPuestaSinTimbreTodaviaNoRestaura() {
        // Caso del auditor [medido]: romperSilencio dispara la guardia ANTES
        // de que Telecom ponga MODE_RINGTONE (modo aún NORMAL). Con la marca
        // dentro de su margen, la guardia NO devuelve a vibración.
        LazarilloStore.setTemporaryQuietMinutes(c, 60);
        LazarilloStore.setLlamadaAlarma(c,
                System.currentTimeMillis() + LazarilloCoreService.LLAMADA_ALARMA_MARGEN_MS);
        audio.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
        audio.setMode(AudioManager.MODE_NORMAL);

        LazarilloCoreService.enforceSafeState(c, "test");

        assertEquals(AudioManager.RINGER_MODE_NORMAL, audio.getRingerMode());
        assertTrue(LazarilloStore.llamadaAlarmaHasta(c) > 0);
        assertFalse(LazarilloStore.llamadaAlarmaSono(c));
    }

    @Test
    public void enforceSafeStateNoSilenciaDuranteLaAlarma() {
        // Zona quiet activa, alarma sonando (RINGTONE): la guardia no baja el
        // tono y registra que ya sonó.
        LazarilloStore.setTemporaryQuietMinutes(c, 60);
        LazarilloStore.setLlamadaAlarma(c,
                System.currentTimeMillis() + LazarilloCoreService.LLAMADA_ALARMA_MARGEN_MS);
        audio.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
        audio.setMode(AudioManager.MODE_RINGTONE);

        LazarilloCoreService.enforceSafeState(c, "test");

        assertEquals(AudioManager.RINGER_MODE_NORMAL, audio.getRingerMode());
        assertTrue(LazarilloStore.llamadaAlarmaSono(c));
    }

    @Test
    public void alTerminarLaLlamadaRestauraElSilencio() {
        // Ya sonó y la llamada terminó (modo NORMAL): limpia y restaura la
        // vibración aunque quede margen en la marca.
        LazarilloStore.setTemporaryQuietMinutes(c, 60);
        LazarilloStore.setLlamadaAlarma(c,
                System.currentTimeMillis() + LazarilloCoreService.LLAMADA_ALARMA_MARGEN_MS);
        LazarilloStore.setLlamadaAlarmaSono(c, true);
        audio.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
        audio.setMode(AudioManager.MODE_NORMAL);

        LazarilloCoreService.enforceSafeState(c, "test");

        assertEquals(0, LazarilloStore.llamadaAlarmaHasta(c));
        assertEquals(AudioManager.RINGER_MODE_VIBRATE, audio.getRingerMode());
    }

    @Test
    public void margenAgotadoSinTimbreSeLimpia() {
        // Nadie llegó a llamar de verdad: pasado el margen, la marca se
        // limpia sola y el quiet vuelve a mandar.
        LazarilloStore.setTemporaryQuietMinutes(c, 60);
        LazarilloStore.setLlamadaAlarma(c, System.currentTimeMillis() - 1);
        audio.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
        audio.setMode(AudioManager.MODE_NORMAL);

        LazarilloCoreService.enforceSafeState(c, "test");

        assertEquals(0, LazarilloStore.llamadaAlarmaHasta(c));
        assertEquals(AudioManager.RINGER_MODE_VIBRATE, audio.getRingerMode());
    }

    @Test
    public void vuelveAlMaximoSiElQuietAcabo() {
        // La llamada-alarma terminó y el quiet ya expiró: vuelve a sonar.
        LazarilloStore.setLlamadaAlarma(c,
                System.currentTimeMillis() + LazarilloCoreService.LLAMADA_ALARMA_MARGEN_MS);
        LazarilloStore.setLlamadaAlarmaSono(c, true);
        audio.setMode(AudioManager.MODE_NORMAL);

        LazarilloCoreService.enforceSafeState(c, "test");

        assertEquals(0, LazarilloStore.llamadaAlarmaHasta(c));
        assertEquals(AudioManager.RINGER_MODE_NORMAL, audio.getRingerMode());
        assertEquals(audio.getStreamMaxVolume(AudioManager.STREAM_RING),
                audio.getStreamVolume(AudioManager.STREAM_RING));
    }
}
