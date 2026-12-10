package org.lazarillo.os;

import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

/**
 * Capturas reales de la pantalla de inicio en cada perfil de simplificación
 * (diseño v2.5): Esencial (1 columna, letra máxima), Medio (2 columnas) y
 * Avanzado (3 columnas, con "Más apps"). Las revisa una persona.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class ProfileScreenshotTest {

    private static Context ctx() {
        return InstrumentationRegistry.getInstrumentation().getTargetContext();
    }

    @After
    public void resetProfile() {
        Context c = ctx();
        LazarilloStore.setProfile(c, ProfileDefaults.ESENCIAL);
        LazarilloStore.setProfileOverrides(c, null);
    }

    private void shoot(String profile) throws Exception {
        Context c = ctx();
        LazarilloStore.setProfile(c, profile);
        LazarilloStore.setProfileOverrides(c, null);
        HomeActivity activity = Robolectric.buildActivity(HomeActivity.class).setup().get();
        Screenshot.capture(activity.getWindow().getDecorView(), "profile-" + profile);
        assertTrue(true);
    }

    @Test
    public void homeEsencial() throws Exception {
        shoot(ProfileDefaults.ESENCIAL);
    }

    @Test
    public void homeMedio() throws Exception {
        shoot(ProfileDefaults.MEDIO);
    }

    @Test
    public void homeAvanzado() throws Exception {
        shoot(ProfileDefaults.AVANZADO);
    }
}
