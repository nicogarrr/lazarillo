package org.lazarillo.os;

import static org.junit.Assert.*;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.drawable.BitmapDrawable;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Escala y decodificación acotada de las fotos de contacto: una foto muy
 * grande no se decodifica a tamaño completo (memoria) y una foto rota cae en
 * iniciales, nunca en un crash.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class PhotoScaleCoreTest {

    @Test
    public void calculaElInSampleSize() {
        // nunca menos de 1
        assertEquals(1, PhotoScaleCore.inSampleSizePara(0, 0, 180));
        assertEquals(1, PhotoScaleCore.inSampleSizePara(400, 300, 180));
        // objetivo: lado mayor <= 2 veces el avatar (180*2 = 360), potencias de 2
        assertEquals(2, PhotoScaleCore.inSampleSizePara(720, 720, 180)); // 720/2=360
        assertEquals(4, PhotoScaleCore.inSampleSizePara(1440, 720, 180)); // /4=360
        assertEquals(8, PhotoScaleCore.inSampleSizePara(2880, 720, 180)); // /8=360
        assertEquals(8, PhotoScaleCore.inSampleSizePara(2881, 100, 180));
        assertEquals(16, PhotoScaleCore.inSampleSizePara(8000, 6000, 180)); // /16=500<720
        // una foto pequeña no se agranda
        assertEquals(1, PhotoScaleCore.inSampleSizePara(100, 80, 180));
    }

    @Test
    public void elLimiteMandaEnElLadoMayorTambienEnVertical() {
        // Mata el mutante Math.max(w,h) -> solo w: una vertical estrecha debe
        // reducirse por su ALTURA igual que una apaisada por su anchura.
        assertEquals(4, PhotoScaleCore.inSampleSizePara(720, 1440, 180));
        assertEquals(8, PhotoScaleCore.inSampleSizePara(300, 4000, 180));
        assertEquals(PhotoScaleCore.inSampleSizePara(4000, 3000, 180),
                PhotoScaleCore.inSampleSizePara(3000, 4000, 180));
        // el factor queda fijado a propósito: 2, no 4 (memoria)
        assertEquals(2, PhotoScaleCore.FACTOR_MAX);
    }

    @Test
    public void fotoGrandeNoSeDecodificaATamanoCompleto() throws Exception {
        File dir = new File(org.robolectric.RuntimeEnvironment.getApplication().getCacheDir(), "pscale");
        dir.mkdirs();
        File f = new File(dir, "grande.jpg");
        Bitmap original = Bitmap.createBitmap(4000, 3000, Bitmap.Config.ARGB_8888);
        try (FileOutputStream os = new FileOutputStream(f)) {
            assertTrue(original.compress(Bitmap.CompressFormat.JPEG, 80, os));
        }
        original.recycle();

        Bitmap b = PhotoScaleCore.decodeBounded(f.getAbsolutePath(), 180);
        assertNotNull(b);
        // sin inSampleSize serían 4000x3000 (48 MB en ARGB_8888); así cabe cómodo
        assertTrue("lado mayor acotado", Math.max(b.getWidth(), b.getHeight()) <= 360 * 2);
        assertTrue("no es una miniatura absurda", b.getWidth() >= 100);
        assertTrue("memoria acotada de verdad", b.getByteCount() <= 4_000_000);
    }

    @Test
    public void entradasMalasDanNullYNoLanzan() throws Exception {
        assertNull(PhotoScaleCore.decodeBounded(null, 180));
        assertNull(PhotoScaleCore.decodeBounded("", 180));
        assertNull(PhotoScaleCore.decodeBounded("/no/existe/foto.jpg", 180));
        assertNull(PhotoScaleCore.decodeBounded("/no/existe/foto.jpg", 0));
        File f = File.createTempFile("pscale-basura", ".jpg");
        try (FileOutputStream os = new FileOutputStream(f)) {
            os.write("<html>error</html>".getBytes());
        }
        assertNull("un HTML de error no es una foto", PhotoScaleCore.decodeBounded(f.getAbsolutePath(), 180));
        f.delete();
    }

    @Test
    public void elCacheEvitaReleerYNoSirveFotosViejas() throws Exception {
        PhotoScaleCore.clearCacheForTests();
        File dir = new File(org.robolectric.RuntimeEnvironment.getApplication().getCacheDir(), "pscale-cache");
        dir.mkdirs();
        File f = new File(dir, "foto.jpg");
        escribeJpeg(f, 600, 400);

        Bitmap primero = PhotoScaleCore.decodeBoundedCached(f.getAbsolutePath(), 180);
        Bitmap segundo = PhotoScaleCore.decodeBoundedCached(f.getAbsolutePath(), 180);
        assertNotNull(primero);
        assertSame("segunda lectura sale del caché", primero, segundo);

        // la familia sube otra foto: mismo path, otra fecha -> otra clave
        assertTrue(f.setLastModified(f.lastModified() + 5_000));
        escribeJpeg(f, 600, 400);
        Bitmap tercero = PhotoScaleCore.decodeBoundedCached(f.getAbsolutePath(), 180);
        assertNotSame("foto reemplazada no sirve la vieja", primero, tercero);
        PhotoScaleCore.clearCacheForTests();
    }

    @Test
    public void recorteCentradoCuadradoSinDistorsion() {
        // cálculo puro
        int[] r = PhotoScaleCore.recorteCentradoCuadrado(4000, 3000);
        assertArrayEquals(new int[] {500, 0, 3000}, r);
        assertArrayEquals(new int[] {0, 500, 3000}, PhotoScaleCore.recorteCentradoCuadrado(3000, 4000));
        assertArrayEquals(new int[] {0, 0, 500}, PhotoScaleCore.recorteCentradoCuadrado(500, 500));

        // bitmap real: 400x200 con una marca blanca en el borde izquierdo.
        // Estirando a cuadrado la marca seguiría viéndose; recortando el
        // cuadrado centrado (x 100..300) desaparece: no hay distorsión.
        Bitmap src = Bitmap.createBitmap(400, 200, Bitmap.Config.ARGB_8888);
        android.graphics.Canvas cv = new android.graphics.Canvas(src);
        cv.drawColor(0xFF336699);
        android.graphics.Paint pt = new android.graphics.Paint();
        pt.setColor(0xFFFFFFFF);
        cv.drawRect(0, 0, 50, 200, pt);

        Bitmap cuadrado = PhotoScaleCore.recortarCentradoCuadrado(src);
        assertEquals(200, cuadrado.getWidth());
        assertEquals(200, cuadrado.getHeight());
        assertEquals("la marca del borde queda fuera", 0xFF336699, cuadrado.getPixel(0, 100));
        assertEquals("el centro se conserva", src.getPixel(200, 100), cuadrado.getPixel(100, 100));
        // una ya cuadrada no se copia
        assertSame(cuadrado, PhotoScaleCore.recortarCentradoCuadrado(cuadrado));
        assertNull(PhotoScaleCore.recortarCentradoCuadrado(null));
    }

    private static void escribeJpeg(File f, int w, int h) throws Exception {
        Bitmap b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        try (FileOutputStream os = new FileOutputStream(f)) {
            assertTrue(b.compress(Bitmap.CompressFormat.JPEG, 80, os));
        }
        b.recycle();
    }

    @Test
    public void avatarDrawableUsaLaDecodificacionAcotada() throws Exception {
        android.content.Context c = org.robolectric.RuntimeEnvironment.getApplication();
        File dir = new File(c.getCacheDir(), "pscale-ui");
        dir.mkdirs();
        File f = new File(dir, "avatar.jpg");
        Bitmap original = Bitmap.createBitmap(3000, 3000, Bitmap.Config.ARGB_8888);
        try (FileOutputStream os = new FileOutputStream(f)) {
            assertTrue(original.compress(Bitmap.CompressFormat.JPEG, 80, os));
        }
        original.recycle();

        android.graphics.drawable.Drawable d =
                Ui.avatarDrawable(c, f.getAbsolutePath(), "NG", 0xFF336699, 90);
        assertTrue(d instanceof BitmapDrawable);
        // sin foto: iniciales, sin crash
        assertNotNull(Ui.avatarDrawable(c, "/no/existe.jpg", "NG", 0xFF336699, 90));
        assertNotNull(Ui.avatarDrawable(c, "", "NG", 0xFF336699, 90));
    }
}
