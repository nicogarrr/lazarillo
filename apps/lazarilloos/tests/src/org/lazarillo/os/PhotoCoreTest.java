package org.lazarillo.os;

import static org.junit.Assert.*;

import org.junit.Test;

import java.io.File;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

public class PhotoCoreTest {
    @Test
    public void rutaDelPropioMayorEsValida() {
        assertTrue(PhotoCore.rutaValida("carmen", "carmen/c1-1700000000.jpg"));
        assertTrue(PhotoCore.rutaValida("carmen", "carmen/abc_DEF-9.png"));
        assertTrue(PhotoCore.rutaValida("carmen", "carmen/x.webp"));
    }

    @Test
    public void rutasAjenasOMalFormadasSeIgnoran() {
        assertFalse(PhotoCore.rutaValida("carmen", "rosa/c1.jpg"));          // otra carpeta
        assertFalse(PhotoCore.rutaValida("carmen", "carmen/../rosa/c1.jpg")); // salto
        assertFalse(PhotoCore.rutaValida("carmen", "carmen/sub/c1.jpg"));     // subcarpeta
        assertFalse(PhotoCore.rutaValida("carmen", "/carmen/c1.jpg"));        // absoluta
        assertFalse(PhotoCore.rutaValida("carmen", "https://x.es/carmen/c1.jpg"));
        assertFalse(PhotoCore.rutaValida("carmen", "carmen/c1.gif"));         // extensión
        assertFalse(PhotoCore.rutaValida("carmen", "carmen/c1"));
        assertFalse(PhotoCore.rutaValida("carmen", "carmen/.jpg"));
        assertFalse(PhotoCore.rutaValida("carmen", "carmen2/c1.jpg"));        // prefijo parecido
        assertFalse(PhotoCore.rutaValida("carmen", ""));
        assertFalse(PhotoCore.rutaValida("carmen", null));
        assertFalse(PhotoCore.rutaValida("", "/c1.jpg"));
        assertFalse(PhotoCore.rutaValida(null, "carmen/c1.jpg"));
        assertFalse(PhotoCore.rutaValida("a/b", "a/b/c1.jpg"));               // elder con barra
    }

    @Test
    public void nombreLocalCambiaConLaRutaYEsEstable() {
        String a = PhotoCore.nombreLocal("carmen/c1-1.jpg");
        assertEquals(a, PhotoCore.nombreLocal("carmen/c1-1.jpg"));
        assertNotEquals(a, PhotoCore.nombreLocal("carmen/c1-2.jpg")); // foto nueva = fichero nuevo
        assertTrue(a.matches("cp-[0-9a-f]{24}\\.img"));
        assertEquals(new File("/d", a), PhotoCore.ficheroLocal(new File("/d"), "carmen/c1-1.jpg"));
    }

    @Test
    public void soloSeAceptanImagenesYDentroDelTope() {
        byte[] jpeg = new byte[100]; jpeg[0] = (byte) 0xFF; jpeg[1] = (byte) 0xD8; jpeg[2] = (byte) 0xFF;
        assertTrue(PhotoCore.esImagen(jpeg));
        byte[] png = new byte[100]; png[0] = (byte) 0x89; png[1] = 'P'; png[2] = 'N'; png[3] = 'G';
        assertTrue(PhotoCore.esImagen(png));
        byte[] webp = new byte[100]; System.arraycopy("RIFF".getBytes(), 0, webp, 0, 4);
        System.arraycopy("WEBP".getBytes(), 0, webp, 8, 4);
        assertTrue(PhotoCore.esImagen(webp));
        byte[] html = "<html><body>error</body></html>".getBytes();
        assertFalse(PhotoCore.esImagen(html)); // un JSON/HTML de error no es una foto
        assertFalse(PhotoCore.esImagen(null));
        assertFalse(PhotoCore.esImagen(new byte[5]));
        byte[] grande = new byte[PhotoCore.MAX_BYTES + 1];
        grande[0] = (byte) 0xFF; grande[1] = (byte) 0xD8; grande[2] = (byte) 0xFF;
        assertFalse(PhotoCore.esImagen(grande));
        byte[] justo = Arrays.copyOf(grande, PhotoCore.MAX_BYTES);
        assertTrue(PhotoCore.esImagen(justo));
    }

    @Test
    public void topeYBucketFijados() {
        // Si cambian, hay que cambiar también la migración 013 (file_size_limit y nombre).
        assertEquals(524288, PhotoCore.MAX_BYTES);
        assertEquals("contact-photos", PhotoCore.BUCKET);
    }

    @Test
    public void huerfanasSoloBorraLasPropiasNoUsadas() {
        Set<String> usados = new HashSet<>(Arrays.asList("cp-aaa.img"));
        Set<String> r = PhotoCore.huerfanas(
                new String[]{"cp-aaa.img", "cp-bbb.img", "contacts.json", "otra.img"}, usados);
        assertEquals(new HashSet<>(Arrays.asList("cp-bbb.img")), r);
        assertTrue(PhotoCore.huerfanas(null, usados).isEmpty());
    }

    @Test
    public void urlDeDescargaUsaElBucketPrivadoAutenticado() {
        assertEquals("https://p.supabase.co/storage/v1/object/authenticated/contact-photos/carmen/c1.jpg",
                PhotoCore.urlDescarga("https://p.supabase.co", "carmen/c1.jpg"));
    }
}
