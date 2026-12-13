package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** Volumen mínimo remoto: suelos de emergencia y aviso si se fuerza (PR3). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class RemoteVolumePolicyTest {

    @Test
    public void emergencyFloorsAreEnforced() {
        assertNotNull(RemoteVolumePolicy.accept(50, 40, 30));
        assertNotNull(RemoteVolumePolicy.accept(100, 100, 100));
        assertNull(RemoteVolumePolicy.accept(40, 40, 30)); // timbre bajo el suelo
        assertNull(RemoteVolumePolicy.accept(50, 30, 30)); // llamadas bajo el suelo
        assertNull(RemoteVolumePolicy.accept(50, 40, 20)); // radio/voz bajo el suelo
        assertNull(RemoteVolumePolicy.accept(55, 40, 30)); // no múltiplo de 10
    }

    @Test
    public void raisingAboveMinimumIsAlwaysFree() {
        VolumeLevels min = RemoteVolumePolicy.accept(50, 40, 30);
        assertFalse(RemoteVolumePolicy.belowMinimum(min, 100, 90, 80));
        assertFalse(RemoteVolumePolicy.shouldNotifyFamily(min, 100, 90, 80, 0L, 1_000L));
    }

    @Test
    public void forcedBelowMinimumNotifiesOncePerHour() {
        VolumeLevels min = RemoteVolumePolicy.accept(50, 40, 30);
        assertTrue(RemoteVolumePolicy.belowMinimum(min, 10, 40, 30));
        assertTrue(RemoteVolumePolicy.shouldNotifyFamily(min, 10, 40, 30, 0L, 5_000L));
        long t0 = 10_000_000L;
        assertFalse(RemoteVolumePolicy.shouldNotifyFamily(min, 10, 40, 30, t0, t0 + 60_000L));
        assertTrue(RemoteVolumePolicy.shouldNotifyFamily(
                min, 10, 40, 30, t0, t0 + RemoteVolumePolicy.FORCED_NOTICE_COOLDOWN_MS));
    }
}
