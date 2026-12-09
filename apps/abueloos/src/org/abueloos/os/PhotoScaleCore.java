package org.abueloos.os;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

/**
 * Fotos de contactos (mejora G): decodificación acotada para pintar en el kiosk.
 * Lógica de escala pura y testable; sin ella, un JPEG de 512 KB (tamaño de
 * archivo acotado, píxeles no) puede decodificar a decenas de MB en memoria y
 * tumbar el móvil (OOM). Con inSampleSize se decodifica ya reducido.
 *
 * Regla: el bitmap decodificado nunca supera 4 veces el lado del avatar en
 * pantalla (basta para que se vea nítido y sobra memoria de sobra). Si la
 * foto no se puede decodificar, devuelve null y la pantalla muestra iniciales.
 */
final class PhotoScaleCore {
    private PhotoScaleCore() {}

    /** Factor de sobremuestreo permitido respecto al lado del avatar. */
    static final int FACTOR_MAX = 4;

    /**
     * Mayor inSampleSize (potencia de 2) que mantiene el lado mayor
     * ≤ maxLado * FACTOR_MAX. Como mínimo 1. Los píxeles reales pueden quedar
     * hasta 2 veces por encima del objetivo por las potencias de 2.
     */
    static int inSampleSizePara(int wPx, int hPx, int maxLadoPx) {
        if (wPx <= 0 || hPx <= 0 || maxLadoPx <= 0) return 1;
        int max = Math.max(wPx, hPx);
        int limite = maxLadoPx * FACTOR_MAX;
        int s = 1;
        // Reduce mientras el siguiente salto siga dejando el lado >= limite;
        // así el decodificado queda en limite o, como mucho, justo por debajo
        // de 2x limite (las potencias de 2 no siempre pueden aterrizar exacto).
        while (max / (s * 2) >= limite && s < (1 << 20)) s *= 2;
        return s;
    }

    /** Decodifica el fichero reducido para un avatar de maxLadoPx; null si falla. */
    static Bitmap decodeBounded(String path, int maxLadoPx) {
        if (path == null || path.isEmpty() || maxLadoPx <= 0) return null;
        BitmapFactory.Options b = new BitmapFactory.Options();
        b.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(path, b);
        if (b.outWidth <= 0 || b.outHeight <= 0) return null; // no es una imagen
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inSampleSize = inSampleSizePara(b.outWidth, b.outHeight, maxLadoPx);
        try {
            return BitmapFactory.decodeFile(path, o);
        } catch (RuntimeException e) {
            return null; // memoria justa o archivo raro: iniciales
        }
    }
}
