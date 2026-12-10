package org.lazarillo.os;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Fotos de contactos editadas a distancia (mejora G): lógica pura y testable del
 * kiosk. La familia sube la foto al bucket privado "contact-photos" (migración
 * 013) y guarda la ruta en elder_contacts.photo_url; aquí se valida esa ruta, se
 * decide el fichero local y se comprueba que lo descargado es una imagen.
 *
 * Reglas honestas:
 *   - La ruta tiene que ser <elder_id>/<nombre>.(jpg|png|webp) del PROPIO mayor.
 *     Una ruta de otra carpeta, con "..", absoluta o con una URL se ignora: el
 *     kiosk nunca descarga nada que no sea de su carpeta.
 *   - Una foto que falla (red, 404, no es imagen, pesa de más) es "sin foto"
 *     (iniciales), nunca un error visible: nada en la BD liga photo_url con el
 *     objeto real.
 * Sin Android: se ensaya en JVM con PhotoCoreTest.
 */
final class PhotoCore {
    private PhotoCore() {}

    static final String BUCKET = "contact-photos";
    /** Mismo tope que el bucket (migración 013). */
    static final int MAX_BYTES = 524_288;

    private static final Pattern NOMBRE = Pattern.compile("[A-Za-z0-9_-]{1,80}\\.(jpg|png|webp)");

    /** true si photoUrl es una ruta de objeto válida dentro de la carpeta de elderId. */
    static boolean rutaValida(String elderId, String photoUrl) {
        if (elderId == null || elderId.isEmpty() || photoUrl == null || photoUrl.isEmpty()) return false;
        if (elderId.indexOf('/') >= 0 || elderId.contains("..")) return false;
        String prefijo = elderId + "/";
        if (!photoUrl.startsWith(prefijo)) return false;
        String nombre = photoUrl.substring(prefijo.length());
        return NOMBRE.matcher(nombre).matches();
    }

    /** Nombre de fichero local estable para una ruta: cambia cuando la familia sube otra foto. */
    static String nombreLocal(String photoUrl) {
        try {
            byte[] h = MessageDigest.getInstance("SHA-256")
                    .digest(photoUrl.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder("cp-");
            for (int i = 0; i < 12; i++) sb.append(String.format("%02x", h[i]));
            return sb.append(".img").toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Los primeros bytes son de un JPEG, PNG o WebP y no se pasa del tope. */
    static boolean esImagen(byte[] b) {
        if (b == null || b.length < 12 || b.length > MAX_BYTES) return false;
        boolean jpeg = (b[0] & 0xFF) == 0xFF && (b[1] & 0xFF) == 0xD8 && (b[2] & 0xFF) == 0xFF;
        boolean png = (b[0] & 0xFF) == 0x89 && b[1] == 'P' && b[2] == 'N' && b[3] == 'G';
        boolean webp = b[0] == 'R' && b[1] == 'I' && b[2] == 'F' && b[3] == 'F'
                && b[8] == 'W' && b[9] == 'E' && b[10] == 'B' && b[11] == 'P';
        return jpeg || png || webp;
    }

    /** Ficheros de fotos del directorio que ya no usa ningún contacto: hay que borrarlos. */
    static Set<String> huerfanas(String[] enDisco, Set<String> usados) {
        Set<String> r = new HashSet<>();
        if (enDisco == null) return r;
        for (String f : enDisco) {
            if (f.startsWith("cp-") && f.endsWith(".img") && !usados.contains(f)) r.add(f);
        }
        return r;
    }

    /** Ruta del objeto para la API REST de Storage (autenticada, bucket privado). */
    static String urlDescarga(String baseUrl, String photoUrl) {
        return baseUrl + "/storage/v1/object/authenticated/" + BUCKET + "/" + photoUrl;
    }

    static File ficheroLocal(File dir, String photoUrl) {
        return new File(dir, nombreLocal(photoUrl));
    }
}
