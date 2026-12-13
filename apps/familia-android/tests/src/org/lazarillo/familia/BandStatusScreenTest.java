package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.util.ArrayList;
import java.util.List;

/**
 * Mejora 6: la pestaña "Estado" de la app Familia muestra la tarjeta Pulsera
 * (habitación, señal, batería) con los datos de elder_band_state. Con los
 * datos de ejemplo: Manolo tiene pulsera con batería 82 % en la cocina y
 * Carmen sin batería recibida (null = "Sin dato", nunca 0).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class BandStatusScreenTest {

    private static List<String> texts(View v) {
        List<String> out = new ArrayList<>();
        collect(v, out);
        return out;
    }

    private static void collect(View v, List<String> out) {
        if (v instanceof TextView) {
            CharSequence t = ((TextView) v).getText();
            if (t != null && t.length() > 0) out.add(t.toString());
        }
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) collect(g.getChildAt(i), out);
        }
    }

    private static boolean shows(View v, String s) {
        for (String t : texts(v)) if (t.contains(s)) return true;
        return false;
    }

    @Test
    public void bandStateModelKeepsAbsentDataNull() throws Exception {
        Models.BandState b = Models.BandState.fromJson(new org.json.JSONObject());
        assertNull("batería ausente no es 0", b.bandBattery);
        assertNull(b.tagId);
        assertEquals("UNKNOWN", b.room);
        assertEquals("NOT_INFERRED", b.lastFallCertainty);
        assertEquals("Sin señal de zonas", b.roomLabel());
        b = Models.BandState.fromJson(new org.json.JSONObject(
                "{\"elder_id\":\"manolo\",\"tag_id\":7,\"room\":\"cocina\",\"zone_state\":\"ok\","
                        + "\"band_battery\":82}"));
        assertEquals(Integer.valueOf(82), b.bandBattery);
        assertEquals("Cocina", b.roomLabel());
        assertEquals("con señal", b.zoneStateLabel());
    }

    @Test
    public void storeExposesSampleBandStates() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        FamilyStore store = a.store();
        Models.BandState manolo = store.bandStateFor("manolo");
        assertNotNull(manolo);
        assertEquals("cocina", manolo.room);
        assertEquals(Integer.valueOf(82), manolo.bandBattery);
        Models.BandState carmen = store.bandStateFor("carmen");
        assertNotNull(carmen);
        assertNull(carmen.bandBattery);
        assertEquals("no_fix", carmen.zoneState);
    }

    @Test
    public void elderJsonKeepsPositionMode() throws Exception {
        // A2 (migración 021): el modo de posición declarado por el móvil se
        // conserva en la copia local; ausente en JSON viejo = "" (modo casa).
        Models.Elder e = new Models.Elder();
        assertEquals("", e.positionMode);
        e.positionMode = "exterior_gps";
        org.json.JSONObject o = e.toJson();
        assertEquals("exterior_gps", o.getString("position_mode"));
        assertEquals("exterior_gps", Models.Elder.fromJson(o).positionMode);
        assertEquals("", Models.Elder.fromJson(new org.json.JSONObject()).positionMode);
    }

    @Test
    public void exteriorFrescoExigeTelemetriaRecienteYPosicion() {
        // A2 (auditoría 10 dic 2026): un position_mode=exterior_gps con
        // telemetría vencida o sin posición publicada NO es evidencia de
        // exterior y no esconde la pulsera.
        long now = 1_700_000_000_000L;
        Models.Elder e = new Models.Elder();
        e.positionMode = "exterior_gps";
        e.hasLiveLocation = true;
        e.telemetryUpdatedAt = now - 60_000L; // 1 min: fresco
        assertTrue(e.exteriorFresco(now));
        e.hasLiveLocation = false; // exterior declarado sin posición publicada
        assertFalse(e.exteriorFresco(now));
        e.hasLiveLocation = true;
        e.telemetryUpdatedAt = now - 31 * 60_000L; // 31 min: vencido
        assertFalse(e.exteriorFresco(now));
        e.telemetryUpdatedAt = 0; // nunca recibida
        assertFalse(e.exteriorFresco(now));
        e.telemetryUpdatedAt = now + 30 * 60_000L; // FUTURA (reloj desviado): no es frescura
        assertFalse(e.exteriorFresco(now));
        e.telemetryUpdatedAt = now + 60_000L; // 1 min de desfase móvil/nube: tolerado
        assertTrue(e.exteriorFresco(now));
        e.positionMode = "sin_posicion"; // exterior declarado sin GPS fresco
        e.telemetryUpdatedAt = now - 60_000L;
        assertFalse(e.exteriorFresco(now));
        e.positionMode = "casa_uwb";
        assertFalse(e.exteriorFresco(now));
    }

    @Test
    public void statusTabShowsBandCardWithRoomAndBattery() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        // La pestaña por defecto es "Estado" y el mayor de ejemplo seleccionado es Manolo.
        View root = a.getWindow().getDecorView();
        assertTrue("cabecera Pulsera", shows(root, "Pulsera"));
        assertTrue("habitación", shows(root, "Cocina"));
        assertTrue("batería", shows(root, "82 %"));
        assertTrue("señal", shows(root, "con señal"));
        Screenshot.capture(root, "mejora6-familia-estado-pulsera");
    }
}
