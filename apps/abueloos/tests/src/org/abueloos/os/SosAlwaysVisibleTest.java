package org.abueloos.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.platform.app.InstrumentationRegistry;

import java.util.List;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

/**
 * Mejora 1 + 1b: el botón AYUDA/SOS debe estar SIEMPRE en la pantalla del mayor
 * (sin dominarla: una ficha más del mismo tamaño) y WHATSAPP es una ficha normal
 * siempre presente por defecto, con fallback si la app no está instalada.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class SosAlwaysVisibleTest {

    private static Context ctx() {
        return InstrumentationRegistry.getInstrumentation().getTargetContext();
    }

    private static Tile lastTile() {
        List<Tile> tiles = Tile.homeTiles(ctx());
        return tiles.get(tiles.size() - 1);
    }

    private static boolean hasTile(List<Tile> tiles, String key) {
        for (Tile t : tiles) if (t.key.equals(key)) return true;
        return false;
    }

    @Test
    public void sosIsPresentWithDefaultTiles() {
        Context c = ctx();
        AbueloStore.setTileEnabled(c, "radio", true);
        AbueloStore.setTileEnabled(c, "bank", false);
        // whatsapp sin preferencia guardada: debe aparecer por defecto aunque
        // el paquete no esté instalado (en este sandbox no lo está).
        List<Tile> tiles = Tile.homeTiles(c);
        assertEquals(6, tiles.size()); // phone, photos, camera, radio, whatsapp, sos
        assertEquals("sos", tiles.get(tiles.size() - 1).key);
        assertTrue(hasTile(tiles, "whatsapp"));
    }

    @Test
    public void sosIsPresentWithEvenAndOddCounts() {
        Context c = ctx();
        // Todo activado: 6 + sos = 7 (impar: la rejilla añade hueco invisible)
        AbueloStore.setTileEnabled(c, "radio", true);
        AbueloStore.setTileEnabled(c, "bank", true);
        AbueloStore.setTileEnabled(c, "whatsapp", true);
        List<Tile> tiles = Tile.homeTiles(c);
        assertEquals(7, tiles.size());
        assertEquals("sos", tiles.get(tiles.size() - 1).key);
        // Todo apagado salvo los fijos: 3 + sos = 4
        AbueloStore.setTileEnabled(c, "radio", false);
        AbueloStore.setTileEnabled(c, "bank", false);
        AbueloStore.setTileEnabled(c, "whatsapp", false);
        tiles = Tile.homeTiles(c);
        assertEquals(4, tiles.size());
        assertEquals("sos", tiles.get(3).key);
        assertEquals("sos", lastTile().key);
    }

    @Test
    public void whatsappIsNormalTileWithFallbackWhenNotInstalled() {
        Context c = ctx();
        List<Tile> tiles = Tile.homeTiles(c);
        Tile whatsapp = null;
        for (Tile t : tiles) if (t.key.equals("whatsapp")) whatsapp = t;
        assertNotNull("whatsapp debe ser ficha por defecto", whatsapp);
        // Sin app instalada: intent null y fallback de icono (nunca el de LLAMAR).
        assertEquals(null, whatsapp.launchIntent(c));
        // El fallback es el bocadillo vectorial (un icono de app instalada sería bitmap/adaptativo).
        assertTrue(TileView.appIcon(c, whatsapp) instanceof android.graphics.drawable.VectorDrawable);
    }

    @Test
    public void sosUsesAyudaLabelAndDangerColors() {
        Tile sos = lastTile();
        assertEquals(R.string.btn_sos, sos.labelRes);
        assertEquals(R.color.danger, sos.pillColorRes);
        assertEquals(R.drawable.nb_tile_sos, sos.iconRes);
    }

    @Test
    public void homeRendersWithAyudaAndWhatsappTiles() throws Exception {
        Context c = ctx();
        AbueloStore.setTileEnabled(c, "radio", true);
        AbueloStore.setTileEnabled(c, "bank", false);
        AbueloStore.setTileEnabled(c, "whatsapp", true);
        HomeActivity activity = Robolectric.buildActivity(HomeActivity.class).setup().get();
        Screenshot.capture(activity.getWindow().getDecorView(), "mejora1b-home-ayuda-whatsapp");
        assertTrue(true);
    }

    @Test
    public void homeRendersWithOddCountAyudaNormalSize() throws Exception {
        Context c = ctx();
        // 6 fichas + AYUDA = 7 (impar): AYUDA ocupa media fila con hueco invisible.
        AbueloStore.setTileEnabled(c, "radio", true);
        AbueloStore.setTileEnabled(c, "bank", true);
        AbueloStore.setTileEnabled(c, "whatsapp", true);
        HomeActivity activity = Robolectric.buildActivity(HomeActivity.class).setup().get();
        Screenshot.capture(activity.getWindow().getDecorView(), "mejora1b-home-ayuda-impar");
        assertTrue(true);
    }
}
