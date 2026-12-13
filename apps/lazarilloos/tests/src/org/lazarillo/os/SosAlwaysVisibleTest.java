package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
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
 * Mejora 1 + 1b (y perfiles v2.5): el botón AYUDA/SOS debe estar SIEMPRE en la
 * pantalla del mayor (sin dominarla: una ficha más del mismo tamaño), en los
 * TRES perfiles de simplificación. WHATSAPP es una ficha normal: por defecto
 * desde Medio; en Esencial solo si la familia la activa como override.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class SosAlwaysVisibleTest {

    private static Context ctx() {
        return InstrumentationRegistry.getInstrumentation().getTargetContext();
    }

    private static void resetProfile() {
        Context c = ctx();
        LazarilloStore.setProfile(c, ProfileDefaults.ESENCIAL);
        LazarilloStore.setProfileOverrides(c, null);
    }

    private static Tile lastTile() {
        List<Tile> tiles = Tile.homeTiles(ctx());
        return tiles.get(tiles.size() - 1);
    }

    private static boolean hasTile(List<Tile> tiles, String key) {
        for (Tile t : tiles) if (t.key.equals(key)) return true;
        return false;
    }

    private static Tile tile(List<Tile> tiles, String key) {
        for (Tile t : tiles) if (t.key.equals(key)) return t;
        return null;
    }

    @Test
    public void sosIsPresentWithDefaultTiles() {
        Context c = ctx();
        resetProfile();
        // Esencial (diseño v2.5): Teléfono, Fotos, Radio, Despertador
        // (allow_elder_alarms por defecto) + AYUDA. Sin WhatsApp.
        List<Tile> tiles = Tile.homeTiles(c);
        assertEquals(5, tiles.size());
        assertTrue(hasTile(tiles, "alarm"));
        assertEquals("sos", tiles.get(tiles.size() - 1).key);
        assertTrue(hasTile(tiles, "phone"));
        assertTrue(hasTile(tiles, "photos"));
        assertTrue(hasTile(tiles, "radio"));
    }

    @Test
    public void sosIsPresentInEveryProfile() {
        Context c = ctx();
        for (String profile : new String[]{
                ProfileDefaults.ESENCIAL, ProfileDefaults.MEDIO, ProfileDefaults.AVANZADO}) {
            LazarilloStore.setProfile(c, profile);
            LazarilloStore.setProfileOverrides(c, null);
            List<Tile> tiles = Tile.homeTiles(c);
            assertEquals("AYUDA siempre la última en " + profile,
                    "sos", tiles.get(tiles.size() - 1).key);
        }
        resetProfile();
    }

    @Test
    public void sosIsPresentWithEvenAndOddCounts() {
        Context c = ctx();
        LazarilloStore.setProfile(c, ProfileDefaults.MEDIO);
        // Todo activado por encima del perfil: 9 + despertador + sos = 11
        for (String key : ProfileDefaults.TOGGLEABLE) LazarilloStore.setTileEnabled(c, key, true);
        List<Tile> tiles = Tile.homeTiles(c);
        assertEquals(11, tiles.size());
        assertEquals("sos", tiles.get(tiles.size() - 1).key);
        // Todo lo opcional apagado: phone + photos + despertador + sos = 4
        for (String key : ProfileDefaults.TOGGLEABLE) LazarilloStore.setTileEnabled(c, key, false);
        tiles = Tile.homeTiles(c);
        assertEquals(4, tiles.size());
        assertEquals("sos", tiles.get(3).key);
        assertEquals("sos", lastTile().key);
        resetProfile();
    }

    @Test
    public void whatsappIsNormalTileWithFallbackWhenNotInstalled() {
        Context c = ctx();
        LazarilloStore.setProfile(c, ProfileDefaults.MEDIO);
        LazarilloStore.setProfileOverrides(c, null);
        List<Tile> tiles = Tile.homeTiles(c);
        Tile whatsapp = tile(tiles, "whatsapp");
        assertNotNull("whatsapp debe ser ficha por defecto desde Medio", whatsapp);
        // Sin app instalada: intent null y reserva de marca propia (nunca el icono de LLAMAR).
        assertEquals(null, whatsapp.launchIntent(c));
        assertNull(TileView.appIcon(c, whatsapp));
        assertEquals(R.drawable.nb_tile_whatsapp_fallback, whatsapp.fallbackRes);
        resetProfile();
    }

    @Test
    public void whatsappCanBeEnabledInEsencialAsOverride() {
        Context c = ctx();
        resetProfile();
        LazarilloStore.setTileEnabled(c, "whatsapp", true);
        assertTrue(hasTile(Tile.homeTiles(c), "whatsapp"));
        resetProfile();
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
        LazarilloStore.setProfile(c, ProfileDefaults.MEDIO);
        LazarilloStore.setProfileOverrides(c, null);
        HomeActivity activity = Robolectric.buildActivity(HomeActivity.class).setup().get();
        Screenshot.capture(activity.getWindow().getDecorView(), "mejora1b-home-ayuda-whatsapp");
        resetProfile();
        assertTrue(true);
    }

    @Test
    public void homeRendersWithOddCountAyudaNormalSize() throws Exception {
        Context c = ctx();
        // 9 fichas + AYUDA = 10: en 3 columnas (Avanzado) AYUDA ocupa un hueco normal.
        LazarilloStore.setProfile(c, ProfileDefaults.AVANZADO);
        LazarilloStore.setProfileOverrides(c, null);
        HomeActivity activity = Robolectric.buildActivity(HomeActivity.class).setup().get();
        Screenshot.capture(activity.getWindow().getDecorView(), "mejora1b-home-ayuda-impar");
        resetProfile();
        assertTrue(true);
    }
}
