package org.lazarillo.os;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.util.LruCache;

import java.io.File;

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

    /**
     * Factor de sobremuestreo permitido respecto al lado del avatar. 2 basta
     * para que se vea nítido y acota la memoria de verdad: con 4, una foto de
     * 4000x3000 y un avatar de 330 px seguían siendo ~11 MB decodificados
     * (reserva del auditor); con 2 quedan en ~3 MB y el fallback son iniciales.
     */
    static final int FACTOR_MAX = 2;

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
        } catch (RuntimeException | Error e) {
            // OOM es un Error, no una RuntimeException: también cae en iniciales.
            // Nunca relanzamos: una foto rota o gorda no puede tumbar el kiosk.
            return null;
        }
    }

    // ---- caché acotado en bytes ---------------------------------------------
    // Las pantallas pintan el mismo avatar muchas veces (listas, llamada,
    // avisos). Sin caché cada pintado relee y redecodifica el archivo.
    // Clave con fecha de modificación: si la familia sube una foto nueva y la
    // sincronización la baja, la clave cambia y no se sirve la vieja.

    /** Tope del caché en bytes (nunca por número de entradas). */
    static final int CACHE_MAX_BYTES = 8 * 1024 * 1024;

    private static final LruCache<String, Bitmap> CACHE =
            new LruCache<String, Bitmap>(CACHE_MAX_BYTES) {
                @Override protected int sizeOf(String k, Bitmap b) {
                    return b == null ? 0 : b.getByteCount();
                }
            };

    /** Como decodeBounded pero con caché; las fotos que fallan no se cachean. */
    static Bitmap decodeBoundedCached(String path, int maxLadoPx) {
        if (path == null || path.isEmpty() || maxLadoPx <= 0) return null;
        File f = new File(path);
        if (!f.exists()) return null;
        String key = path + "|" + f.lastModified() + "|" + maxLadoPx;
        Bitmap hit = CACHE.get(key);
        if (hit != null && !hit.isRecycled()) return hit;
        Bitmap b = decodeBounded(path, maxLadoPx);
        if (b != null) CACHE.put(key, b);
        return b;
    }

    /** Solo tests: vacía el caché entre pruebas. */
    static void clearCacheForTests() {
        CACHE.evictAll();
    }

    // ---- recorte centrado cuadrado ------------------------------------------
    // Ui escalaba la foto directamente a px*px: una foto 4:3 o vertical salía
    // DEFORMADA (estirada). Primero se recorta el cuadrado centrado y luego se
    // escala: la cara queda centrada y sin distorsión.

    /** {x, y, lado} del mayor cuadrado centrado en w*h. */
    static int[] recorteCentradoCuadrado(int w, int h) {
        int lado = Math.min(w, h);
        return new int[] {(w - lado) / 2, (h - lado) / 2, lado};
    }

    /** Recorta el cuadrado centrado; si ya es cuadrada devuelve el mismo bitmap. */
    static Bitmap recortarCentradoCuadrado(Bitmap src) {
        if (src == null) return null;
        int[] r = recorteCentradoCuadrado(src.getWidth(), src.getHeight());
        if (r[2] == src.getWidth() && r[2] == src.getHeight()) return src;
        try {
            return Bitmap.createBitmap(src, r[0], r[1], r[2], r[2]);
        } catch (RuntimeException | Error e) {
            return null; // como arriba: iniciales, nunca un crash
        }
    }
}
