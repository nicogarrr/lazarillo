package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Política de voz sin conexión (AbueloOS 3.4, MIT, adaptada): una voz de
 * red nunca gana a una instalada, y el resumen de {@link VoiceCheck} dice
 * la verdad cuando no hay voz local.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class VoiceCheckTest {

    @Test
    public void vozSinConexionEsEspanolaLocalEInstalada() {
        assertTrue(VoiceCheck.isOfflineSpanish("es", false, false));
        assertTrue(VoiceCheck.isOfflineSpanish("ES", false, false));
        assertFalse(VoiceCheck.isOfflineSpanish("es", true, false));
        assertFalse(VoiceCheck.isOfflineSpanish("es", false, true));
        assertFalse(VoiceCheck.isOfflineSpanish("it", false, false));
        assertFalse(VoiceCheck.isOfflineSpanish(null, false, false));
    }

    @Test
    public void vozLocalGanaSiempreAUnaDeRed() {
        int local = VoiceSpeaker.spanishVoiceScore("es", "MX", false, false, 100, "es-mx-local");
        int network = VoiceSpeaker.spanishVoiceScore(
                "es", "ES", true, false, 500, "es-es-neural-wavenet");
        assertTrue(local > network);
        // Sin ninguna local, la de red sigue siendo candidata (no dejar mudo).
        assertTrue(network >= 0);
        // Una voz no instalada tampoco gana a una local.
        int notInstalled = VoiceSpeaker.spanishVoiceScore(
                "es", "ES", false, true, 500, "es-es-neural");
        assertTrue(local > notInstalled);
        // Y una voz que no es española nunca se elige.
        assertTrue(VoiceSpeaker.spanishVoiceScore("en", "US", false, false, 500, "en-us") < 0);
    }

    @Test
    public void resumenConVozLocalElegida() {
        String text = VoiceCheck.describe(2, 1, "es-ES", 212, false);
        assertTrue(text.contains("2 de España"));
        assertTrue(text.contains("es-ES"));
        assertTrue(text.contains("212"));
    }

    @Test
    public void resumenSinVozLocalLoDiceClaro() {
        String text = VoiceCheck.describe(0, 0, null, 212, false);
        assertTrue(text.contains("No hay voz española sin conexión"));
        assertTrue(text.contains("212"));
    }

    @Test
    public void resumenSinListaDeVocesNoInventa() {
        String text = VoiceCheck.describe(0, 0, null, 0, true);
        assertTrue(text.contains("No se pudieron listar"));
        assertFalse(text.contains("No hay voz española"));
    }
}
