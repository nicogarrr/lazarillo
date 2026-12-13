package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.Test;

/**
 * Tarjeta familia de volumen mínimo (PR3, tras flag): pasos de 10 sin bajar
 * del suelo de emergencia, payload del upsert a elder_volume_settings y
 * texto del aviso de forzado. Reglas puras de VolumeArgs (PR1).
 */
public class RemoteVolumeCardTest {

    @Test
    public void flagApagadoPorDefecto() {
        assertFalse(RemoteVolumeCard.ENABLED);
    }

    @Test
    public void sinFilaEnLaNubeTodoAlMaximo() {
        RemoteVolumeCard.State s = RemoteVolumeCard.State.fromCloud(null);
        assertEquals(100, s.draft.ring);
        assertFalse(s.dirty());
        assertTrue(s.summary().contains("todo al máximo"));
    }

    @Test
    public void bajarNuncaCruzaElSuelo() {
        RemoteVolumeCard.State s = RemoteVolumeCard.State.fromCloud(
                new VolumeArgs.Levels(60, 50, 40));
        s = s.stepped(VolumeArgs.RING, -5);
        s = s.stepped(VolumeArgs.CALL, -5);
        s = s.stepped(VolumeArgs.MEDIA, -5);
        assertEquals(50, s.draft.ring);
        assertEquals(40, s.draft.call);
        assertEquals(30, s.draft.media);
        assertFalse(s.canLower(VolumeArgs.RING));
        assertTrue(s.dirty());
    }

    @Test
    public void subirNoPasaDeCien() {
        RemoteVolumeCard.State s = RemoteVolumeCard.State.fromCloud(
                new VolumeArgs.Levels(90, 90, 90));
        s = s.stepped(VolumeArgs.RING, 5);
        assertEquals(100, s.draft.ring);
        assertFalse(s.canRaise(VolumeArgs.RING));
    }

    @Test
    public void payloadDelUpsert() {
        String body = RemoteVolumeCard.settingsPayload("mayor-1",
                new VolumeArgs.Levels(70, 60, 50));
        assertEquals("{\"elder_id\":\"mayor-1\",\"ring_pct\":70,\"call_pct\":60,\"media_pct\":50}",
                body);
    }

    @Test
    public void payloadBajoSueloFallaCerrado() {
        try {
            RemoteVolumeCard.settingsPayload("mayor-1", new VolumeArgs.Levels(30, 60, 50));
            fail("debió rechazar timbre 30");
        } catch (IllegalArgumentException expected) {
            // fail-closed: nada se envía bajo el suelo
        }
    }

    @Test
    public void filaInvalidaDeLaNubeEsNull() {
        assertNull(RemoteVolumeCard.levelsFromRow(30, 60, 50));
        assertEquals(70, RemoteVolumeCard.levelsFromRow(70, 60, 50).ring);
    }

    @Test
    public void avisoDeForzadoConContador() {
        assertTrue(RemoteVolumeCard.forcedNoticeText("ring", 1).contains("timbre"));
        assertTrue(RemoteVolumeCard.forcedNoticeText("ring", 3).contains("3 veces hoy"));
    }
}
