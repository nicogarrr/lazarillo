package org.lazarillo.familia;

import java.util.regex.Pattern;

/**
 * Fotos de contactos editables a distancia (mejora G), lado Familia: lógica pura de
 * la subida al bucket privado "contact-photos" (migración 013). Sin Android: se
 * ensaya en JVM con PhotoUploadCoreTest.
 *
 *   - La ruta es <elder_id>/<contacto>-<marca de tiempo>.jpg. Cada cambio de foto
 *     usa una ruta NUEVA: así el kiosk (que guarda por ruta) siempre descarga la
 *     foto nueva y nunca enseña una vieja de caché.
 *   - La foto se reduce hasta caber en 512 KB (el tope del bucket y del kiosk).
 *   - Los objetos antiguos no se borran del bucket (limpieza pendiente [sin verificar]).
 */
final class PhotoUploadCore {
    private PhotoUploadCore() {}

    static final int MAX_BYTES = 524_288;

    /** Comprime la foto a (lado máximo, calidad JPEG); null si no se pudo. */
    interface Compressor {
        byte[] compress(int maxSide, int quality);
    }

    /** Escalones de menos a más reducción: el primero que cabe gana. */
    static final int[][] PASOS = {{720, 85}, {720, 70}, {560, 70}, {400, 60}, {300, 50}};

    /** Primer resultado de 1..MAX_BYTES bytes, o null si ningún escalón cabe. */
    static byte[] ajustar(Compressor c) {
        for (int[] p : PASOS) {
            byte[] b = c.compress(p[0], p[1]);
            if (b != null && b.length > 0 && b.length <= MAX_BYTES) return b;
        }
        return null;
    }

    private static final Pattern SEGURO = Pattern.compile("[A-Za-z0-9_-]+");

    /** Ruta de objeto; null si el mayor no es seguro como carpeta (vacío, con barra...). */
    static String rutaObjeto(String elderId, String contactId, long marcaMs) {
        if (elderId == null || !SEGURO.matcher(elderId).matches()) return null;
        if (contactId == null || contactId.isEmpty()) return null;
        String id = contactId.replaceAll("[^A-Za-z0-9_-]", "_");
        if (id.length() > 60) id = id.substring(0, 60);
        return elderId + "/" + id + "-" + Math.max(0, marcaMs) + ".jpg";
    }

    /** Path REST de Storage para subir (POST, objeto nuevo). */
    static String pathSubida(String ruta) {
        return "storage/v1/object/contact-photos/" + ruta;
    }
}
