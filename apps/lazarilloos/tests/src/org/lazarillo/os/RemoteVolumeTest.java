package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * Volumen mínimo remoto (PR3, migración 022): suelo de emergencia, rechazo
 * entero bajo suelo, solo-sube, silencio temporal y aviso de forzado
 * deduplicado por grupo/día. Lógica pura de RemoteVolume + VolumeLevels.
 */
public class RemoteVolumeTest {

    @Test
    public void suelosDeEmergencia() {
        assertEquals(50, RemoteVolume.emergencyFloor(RemoteVolume.RING));
        assertEquals(40, RemoteVolume.emergencyFloor(RemoteVolume.CALL));
        assertEquals(30, RemoteVolume.emergencyFloor(RemoteVolume.MEDIA));
    }

    @Test
    public void filaBajoSueloSeRechazaEnteraConMotivo() {
        RemoteVolume.Row row = RemoteVolume.fromRow(30, 100, 100, 2000, 1000);
        assertNull(row.levels);
        assertNotNull(row.error);
        assertTrue(row.error.contains("50"));
        assertFalse(row.isNew);
    }

    @Test
    public void filaValidaYNuevaSoloSiUpdatedAtAvanza() {
        RemoteVolume.Row nueva = RemoteVolume.fromRow(70, 60, 50, 2000, 1000);
        assertNotNull(nueva.levels);
        assertNull(nueva.error);
        assertTrue(nueva.isNew);
        RemoteVolume.Row vieja = RemoteVolume.fromRow(70, 60, 50, 1000, 1000);
        assertNotNull(vieja.levels);
        assertFalse(vieja.isNew);
    }

    @Test
    public void sinMinimosTodoAlMaximo() {
        VolumeLevels e = RemoteVolume.effective(null);
        assertEquals(100, e.ring);
        assertEquals(100, e.call);
        assertEquals(100, e.media);
    }

    @Test
    public void silencioTemporalNoAplicaNiAvisaYDejaPendiente() {
        VolumeLevels levels = VolumeLevels.of(70, 60, 50);
        RemoteVolume.Plan p = RemoteVolume.plan(levels, true, true, new int[]{0, 0, 0});
        assertFalse(p.applyExact);
        assertFalse(p.raiseOnly);
        assertTrue(p.pendingAfter);
        for (boolean f : p.forced) assertFalse(f);
    }

    @Test
    public void minimosNuevosSeAplicanExactosUnaVezSinAviso() {
        VolumeLevels levels = VolumeLevels.of(70, 60, 50);
        // Aunque algo esté bajo el mínimo, aplicar la orden no es un forzado.
        RemoteVolume.Plan p = RemoteVolume.plan(levels, false, true, new int[]{10, 10, 10});
        assertTrue(p.applyExact);
        assertTrue(p.raiseOnly);
        assertFalse(p.pendingAfter);
        for (boolean f : p.forced) assertFalse(f);
    }

    @Test
    public void forzadoBajoElMinimoSeDetectaPorGrupo() {
        VolumeLevels levels = VolumeLevels.of(70, 60, 50);
        RemoteVolume.Plan p = RemoteVolume.plan(levels, false, false, new int[]{40, 60, 90});
        assertFalse(p.applyExact);
        assertTrue(p.raiseOnly);
        assertTrue(p.forced[RemoteVolume.RING]);
        assertFalse(p.forced[RemoteVolume.CALL]); // justo en el mínimo: no es forzado
        assertFalse(p.forced[RemoteVolume.MEDIA]); // subido a mano: se respeta
    }

    @Test
    public void sinLecturaNoSeInventaForzado() {
        VolumeLevels levels = VolumeLevels.of(70, 60, 50);
        RemoteVolume.Plan p = RemoteVolume.plan(levels, false, false, new int[]{-1, -1, -1});
        for (boolean f : p.forced) assertFalse(f);
    }

    @Test
    public void avisoUnicoPorGrupoYDia() {
        assertEquals(RemoteVolume.noticeKey(RemoteVolume.RING, "2026-12-13"),
                RemoteVolume.noticeKey(RemoteVolume.RING, "2026-12-13"));
        assertFalse(RemoteVolume.noticeKey(RemoteVolume.RING, "2026-12-13")
                .equals(RemoteVolume.noticeKey(RemoteVolume.RING, "2026-12-14")));
        assertTrue(RemoteVolume.forcedText(RemoteVolume.RING).contains("timbre"));
    }

    @Test
    public void enforceSoloSubeYAlarmaAlMaximo() {
        // Streams falsos: alarma=0, timbre=1, llamadas=2, media=3 (max 10).
        final int[] vol = {3, 4, 10, 9};
        VolumeLevels.Streams fake = new VolumeLevels.Streams() {
            public int min(int stream) { return 0; }
            public int max(int stream) { return 10; }
            public int get(int stream) { return vol[stream]; }
            public void set(int stream, int index) { vol[stream] = index; }
            public void failed(int stream, RuntimeException e) { throw e; }
        };
        VolumeLevels.Groups groups = new VolumeLevels.Groups(
                new int[]{0}, new int[]{1}, new int[]{2}, new int[]{3});
        VolumeLevels.enforce(fake, groups, VolumeLevels.of(70, 60, 50), false);
        assertEquals(10, vol[0]); // alarma siempre al máximo
        assertEquals(7, vol[1]);  // timbre restaurado al mínimo 70 %
        assertEquals(10, vol[2]); // llamadas subidas a mano: no se bajan
        assertEquals(9, vol[3]);  // media por encima del mínimo: se respeta
    }

    @Test
    public void pctOf() {
        assertEquals(50, RemoteVolume.pctOf(5, 10));
        assertEquals(-1, RemoteVolume.pctOf(5, 0));
        assertEquals(100, RemoteVolume.pctOf(15, 10));
    }
}
