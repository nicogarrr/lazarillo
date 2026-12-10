package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.media.AudioManager;
import android.view.KeyEvent;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Bloqueo del volumen (9 dic 2026, hilo de usuarios de LazarilloOS: "volumen de
 * llamadas"): los botones laterales se tragan en las pantallas de LazarilloOS y,
 * si el volumen de llamada baja, el servicio lo vuelve a subir al máximo.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class VolumeKeyBlockTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
    }

    @Test
    public void volumeKeysAreSwallowed() {
        assertTrue(Ui.blockVolumeKeys(c,
                new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_VOLUME_DOWN)));
        assertTrue(Ui.blockVolumeKeys(c,
                new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_VOLUME_UP)));
        assertTrue(Ui.blockVolumeKeys(c,
                new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_VOLUME_MUTE)));
    }

    @Test
    public void otherKeysPassThrough() {
        assertFalse(Ui.blockVolumeKeys(c,
                new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_BACK)));
        assertFalse(Ui.blockVolumeKeys(c,
                new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_DPAD_CENTER)));
        assertFalse(Ui.blockVolumeKeys(c, null));
    }

    @Test
    public void loweredCallVolumeIsRaisedBackToMax() {
        AudioManager audio = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        audio.setStreamVolume(AudioManager.STREAM_VOICE_CALL, 1, 0);
        LazarilloCoreService.enforceSafeState(c, "test");
        assertEquals(audio.getStreamMaxVolume(AudioManager.STREAM_VOICE_CALL),
                audio.getStreamVolume(AudioManager.STREAM_VOICE_CALL));
    }
}
