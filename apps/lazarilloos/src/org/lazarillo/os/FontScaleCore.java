package org.lazarillo.os;

/**
 * Tamaño de letra del kiosco frente al ajuste del sistema (accesibilidad).
 *
 * Antes {@code Ui.text} usaba DIP: el ajuste «Tamaño de letra» de Android
 * (el que una familia sube para un mayor con baja visión) no cambiaba nada
 * en la pantalla del mayor. Ahora el texto escala con ese ajuste, acotado:
 * por debajo de 0,85 la letra dejaría de ser legible para el perfil del
 * kiosco y por encima de 1,30 las tarjetas fijas de la home recortan el
 * texto. El tope es un compromiso de layout, no una negación del ajuste:
 * 1,30 sobre bases de 20-30 dp ya es letra muy grande, y TalkBack/Switch
 * Access no dependen de este factor.
 *
 * Lógica pura, sin Android: los tests de host la cubren entera.
 */
final class FontScaleCore {
    static final float MIN_SCALE = 0.85f;
    static final float MAX_SCALE = 1.30f;

    private FontScaleCore() {}

    /** Escala efectiva: NaN/infinito o valores absurdos caen a 1 (sin escalar). */
    static float clampScale(float fontScale) {
        if (Float.isNaN(fontScale) || Float.isInfinite(fontScale) || fontScale <= 0f) return 1f;
        if (fontScale < MIN_SCALE) return MIN_SCALE;
        if (fontScale > MAX_SCALE) return MAX_SCALE;
        return fontScale;
    }

    /** Píxeles de texto para un tamaño base en dp, densidad y fontScale del sistema. */
    static float textPx(float sizeDp, float density, float fontScale) {
        float d = (Float.isNaN(density) || density <= 0f) ? 1f : density;
        return sizeDp * d * clampScale(fontScale);
    }
}
