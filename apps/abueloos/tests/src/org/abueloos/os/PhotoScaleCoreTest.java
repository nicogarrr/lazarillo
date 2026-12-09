package org.abueloos.os;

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
        // objetivo: lado mayor <= 4 veces el avatar (180*4 = 720)
        assertEquals(1, PhotoScaleCore.inSampleSizePara(720, 720, 180));
        assertEquals(2, PhotoScaleCore.inSampleSizePara(1440, 720, 180));
        assertEquals(4, PhotoScaleCore.inSampleSizePara(2880, 720, 180)); // 2880/4=720
        assertEquals(4, PhotoScaleCore.inSampleSizePara(2881, 100, 180));
        assertEquals(8, PhotoScaleCore.inSampleSizePara(8000, 6000, 180));
        // una foto pequeña no se agranda
        assertEquals(1, PhotoScaleCore.inSampleSizePara(100, 80, 180));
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
        assertTrue("lado mayor acotado", Math.max(b.getWidth(), b.getHeight()) <= 720 * 2);
        assertTrue("no es una miniatura absurda", b.getWidth() >= 100);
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
