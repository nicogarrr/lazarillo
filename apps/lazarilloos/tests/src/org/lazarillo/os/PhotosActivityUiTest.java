package org.lazarillo.os;

import static org.junit.Assert.*;

import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.os.Environment;
import android.view.View;
import android.view.WindowManager;

import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowEnvironment;
import org.robolectric.shadows.ShadowLooper;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.concurrent.TimeUnit;

/** El marco automático usa solo PNG sintéticos y almacenamiento de Robolectric. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class PhotosActivityUiTest {
    private ActivityController<PhotosActivity> pantalla;

    private void abrir(boolean automatico, int fotos) throws Exception {
        Context app = RuntimeEnvironment.getApplication();
        File sd = new File(app.getCacheDir(), "sd-simulada");
        ShadowEnvironment.setExternalStorageDirectory(sd.toPath());
        assertEquals(sd, Environment.getExternalStorageDirectory());
        File album = new File(sd, "Pictures");
        assertTrue(album.mkdirs());
        for (int i = 0; i < fotos; i++) {
            Bitmap color = Bitmap.createBitmap(16, 16, Bitmap.Config.ARGB_8888);
            color.eraseColor(0xff000000 | (0xff << (i * 8)));
            try (FileOutputStream out = new FileOutputStream(new File(album, i + ".png"))) {
                assertTrue(color.compress(Bitmap.CompressFormat.PNG, 100, out));
            }
        }
        Intent intent = new Intent(app, PhotosActivity.class)
                .putExtra(PhotosActivity.EXTRA_SLIDESHOW, automatico);
        pantalla = Robolectric.buildActivity(PhotosActivity.class, intent).setup();
    }

    @After public void cerrar() {
        if (pantalla != null) pantalla.close();
    }

    private View texto(String fragmento) {
        ArrayList<View> vistas = new ArrayList<>();
        pantalla.get().getWindow().getDecorView().findViewsWithText(
                vistas, fragmento, View.FIND_VIEWS_WITH_TEXT);
        assertEquals(fragmento, 1, vistas.size());
        return vistas.get(0);
    }

    private boolean mantienePantalla() {
        return (pantalla.get().getWindow().getAttributes().flags
                & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) != 0;
    }

    private static void pasa(long ms) {
        ShadowLooper.shadowMainLooper().idleFor(ms, TimeUnit.MILLISECONDS);
    }

    private void cambioManual(String boton, String elegida) throws Exception {
        abrir(true, 3);
        assertTrue(mantienePantalla());
        texto("Foto 1 de 3");
        pasa(11_900);
        assertTrue(texto(boton).performClick());
        texto(elegida);
        pasa(100); // se habría ejecutado el avance programado al abrir
        texto(elegida);
        assertFalse(mantienePantalla());
        pantalla.pause().resume();
        pasa(24_000);
        texto(elegida);
        assertFalse(mantienePantalla());
    }

    @Test public void siguienteCancelaElAvancePendiente() throws Exception {
        cambioManual("SIGUIENTE", "Foto 2 de 3");
    }

    @Test public void anteriorCancelaElAvancePendiente() throws Exception {
        cambioManual("ANTERIOR", "Foto 3 de 3");
    }

    @Test public void alPausarSeLiberaLaPantallaYAlVolverHayUnSoloReloj() throws Exception {
        abrir(true, 3);
        pasa(12_000);
        texto("Foto 2 de 3");
        pantalla.pause();
        assertFalse(mantienePantalla());
        pasa(24_000);
        texto("Foto 2 de 3");
        pantalla.resume();
        assertTrue(mantienePantalla());
        pasa(11_999);
        texto("Foto 2 de 3");
        pasa(1);
        texto("Foto 3 de 3");
    }

    @Test public void albumVacioNoMantieneLaPantallaEncendida() throws Exception {
        abrir(true, 0);
        texto("Álbum familiar");
        assertFalse(mantienePantalla());
    }

    @Test public void abrirSinMarcoNoIniciaUnPase() throws Exception {
        abrir(false, 3);
        pasa(12_000);
        texto("Foto 1 de 3");
        assertFalse(mantienePantalla());
    }

    @Test public void recrearLaVistaNoReanudaElPaseTrasUnaEleccionManual() throws Exception {
        abrir(true, 3);
        assertTrue(texto("SIGUIENTE").performClick());
        pantalla.recreate();
        assertFalse(mantienePantalla());
        pasa(12_000);
        texto("Foto 2 de 3");
    }
}
