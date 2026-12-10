package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

import android.app.Application;
import android.content.Intent;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class TelecomHelperTest {

    @Test
    public void dialOnlyFor112UsesActionDialAndNeverActionCall() {
        Application app = ApplicationProvider.getApplicationContext();
        TelecomHelper.dialOnly(app, "112");

        Intent started = Shadows.shadowOf(app).getNextStartedActivity();
        assertNotNull("dialOnly debe abrir el marcador", started);
        assertEquals(Intent.ACTION_DIAL, started.getAction());
        assertEquals("tel:112", started.getDataString());
    }

    @Test
    public void placeDirectCallFor112DegradesToDialAndNeverActionCall() {
        Application app = ApplicationProvider.getApplicationContext();
        TelecomHelper.placeDirectCall(app, "112");

        Intent started = Shadows.shadowOf(app).getNextStartedActivity();
        assertNotNull("placeDirectCall debe degradar a marcador, no llamar", started);
        assertEquals(Intent.ACTION_DIAL, started.getAction());
        assertEquals("tel:112", started.getDataString());
    }

    @Test
    public void emergencyNumbersAreDetectedAndNormalNumbersAreNot() {
        assertTrue(TelecomHelper.esNumeroEmergencia("112"));
        assertTrue(TelecomHelper.esNumeroEmergencia("+34 112"));
        assertTrue(TelecomHelper.esNumeroEmergencia("061"));
        assertTrue(TelecomHelper.esNumeroEmergencia("091"));
        assertFalse(TelecomHelper.esNumeroEmergencia("600111222"));
        assertFalse(TelecomHelper.esNumeroEmergencia("+34 600111222"));
    }
}
