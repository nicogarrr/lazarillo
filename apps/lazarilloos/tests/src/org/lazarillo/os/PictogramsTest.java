package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Pictogramas opcionales y más páginas de accesos (AbueloOS 3.4, MIT,
 * adaptado): minúsculas con AYUDA intacta, un pictograma por ficha y
 * paginación que nunca esconde AYUDA/SOS ni cambia una página que ya cabe.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class PictogramsTest {

    @Test
    public void plainLabelsLowercaseExceptSosAndBrands() {
        assertEquals("Llamar", Pictograms.plainLabel("phone", "LLAMAR"));
        assertEquals("Cámara", Pictograms.plainLabel("camera", "CÁMARA"));
        assertEquals("Mi banco", Pictograms.plainLabel("bank", "MI BANCO"));
        assertEquals("Más apps", Pictograms.plainLabel("more_apps", "MÁS APPS"));
        assertEquals("Más cosas", Pictograms.plainLabel("more_page", "MÁS COSAS"));
        assertEquals("AYUDA", Pictograms.plainLabel("sos", "AYUDA"));
        assertEquals("WhatsApp", Pictograms.plainLabel("whatsapp", "WHATSAPP"));
        assertEquals("YouTube", Pictograms.plainLabel("youtube", "YOUTUBE"));
        assertEquals("", Pictograms.plainLabel("phone", ""));
    }

    @Test
    public void everyHomeKeyHasAPictogramExceptBus() {
        for (String key : Arrays.asList("phone", "photos", "camera", "radio",
                "whatsapp", "messages", "bank", "maps", "more_apps", "internet",
                "youtube", "alarm", "teleasistencia", "more_page", "sos")) {
            assertNotEquals(key, 0, Pictograms.symbolRes(key));
        }
        // BUS conserva su ilustración propia: sin pictograma claro no se inventa.
        assertEquals(0, Pictograms.symbolRes("bus"));
        assertEquals(0, Pictograms.symbolRes(null));
    }

    private static List<String> keys(List<Tile> tiles) {
        List<String> out = new ArrayList<>();
        for (Tile t : tiles) out.add(t.key);
        return out;
    }

    @Test
    public void singlePageUnchangedWhenEverythingFits() {
        List<Tile> tiles = Arrays.asList(
                named("phone"), named("photos"), named("radio"), named("sos"));
        List<List<Tile>> pages = Tile.pages(tiles, 1);
        assertEquals(1, pages.size());
        assertEquals(Arrays.asList("phone", "photos", "radio", "sos"), keys(pages.get(0)));
    }

    @Test
    public void extraAccessesPaginateWithSosPinnedOnEveryPage() {
        // Esencial (1 columna, 4 celdas): 5 accesos + AYUDA = 3 páginas.
        List<Tile> tiles = Arrays.asList(named("phone"), named("photos"),
                named("radio"), named("alarm"), named("internet"), named("sos"));
        List<List<Tile>> pages = Tile.pages(tiles, 1);
        assertEquals(3, pages.size());
        assertEquals(Arrays.asList("phone", "photos", "more_page", "sos"),
                keys(pages.get(0)));
        assertEquals(Arrays.asList("radio", "alarm", "more_page", "sos"),
                keys(pages.get(1)));
        assertEquals(Arrays.asList("internet", "back_page", "sos"),
                keys(pages.get(2)));
        assertEquals("sos", keys(pages.get(2)).get(keys(pages.get(2)).size() - 1));
        // Ningún acceso se pierde ni se duplica entre páginas.
        List<String> all = new ArrayList<>();
        for (List<Tile> page : pages) {
            for (String k : keys(page)) {
                if (!k.equals("more_page") && !k.equals("back_page") && !k.equals("sos")) {
                    all.add(k);
                }
            }
        }
        assertEquals(Arrays.asList("phone", "photos", "radio", "alarm", "internet"), all);
    }

    @Test
    public void medioPagesHoldEightCells() {
        List<Tile> tiles = new ArrayList<>();
        for (String k : Arrays.asList("phone", "photos", "camera", "radio",
                "whatsapp", "messages", "bank", "maps", "youtube", "internet")) {
            tiles.add(named(k));
        }
        tiles.add(named("sos"));
        List<List<Tile>> pages = Tile.pages(tiles, 2);
        assertEquals(2, pages.size());
        assertTrue(pages.get(0).size() <= 8);
        assertTrue(pages.get(1).size() <= 8);
        assertEquals("sos", keys(pages.get(0)).get(pages.get(0).size() - 1));
        assertEquals("sos", keys(pages.get(1)).get(pages.get(1).size() - 1));
    }

    /** Ficha mínima con esa clave: para paginar solo importa la clave. */
    private static Tile named(String key) {
        return new Tile(key, 0, 0, 0, 0, null, null, 0);
    }
}
