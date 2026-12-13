package org.lazarillo.os;

import static org.junit.Assert.assertEquals;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * El ajuste «Tamaño de letra» del sistema llega a la pantalla del mayor,
 * acotado para que las tarjetas fijas no recorten el texto (accesibilidad).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class FontScaleCoreTest {

    @Test
    public void escalaNormalPasaTalCual() {
        assertEquals(1f, FontScaleCore.clampScale(1f), 0.001f);
        assertEquals(1.15f, FontScaleCore.clampScale(1.15f), 0.001f);
        assertEquals(0.85f, FontScaleCore.clampScale(0.85f), 0.001f);
        assertEquals(1.30f, FontScaleCore.clampScale(1.30f), 0.001f);
    }

    @Test
    public void extremosSeAcotan() {
        // Letra enorme del sistema: crece hasta el tope de layout, no sin límite.
        assertEquals(FontScaleCore.MAX_SCALE, FontScaleCore.clampScale(2f), 0.001f);
        // Letra mínima del sistema: el kiosco nunca baja de legible.
        assertEquals(FontScaleCore.MIN_SCALE, FontScaleCore.clampScale(0.5f), 0.001f);
    }

    @Test
    public void valoresInvalidosNoEscalan() {
        assertEquals(1f, FontScaleCore.clampScale(Float.NaN), 0.001f);
        assertEquals(1f, FontScaleCore.clampScale(Float.POSITIVE_INFINITY), 0.001f);
        assertEquals(1f, FontScaleCore.clampScale(0f), 0.001f);
        assertEquals(1f, FontScaleCore.clampScale(-1f), 0.001f);
    }

    @Test
    public void textPxCombinaBaseDensidadYEscala() {
        assertEquals(20f, FontScaleCore.textPx(20f, 1f, 1f), 0.001f);
        assertEquals(52f, FontScaleCore.textPx(20f, 2f, 1.30f), 0.001f);
        assertEquals(40f, FontScaleCore.textPx(20f, 2f, Float.NaN), 0.001f);
        assertEquals(20f, FontScaleCore.textPx(20f, 0f, 1f), 0.001f);
    }
}
