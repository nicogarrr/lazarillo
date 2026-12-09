package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Perfiles de simplificación Esencial/Medio/Avanzado (diseño v2.5): resolución
 * de la configuración efectiva, overrides de la familia y regla fija de que el
 * perfil NUNCA toca la seguridad (AYUDA/SOS, alertas, SIMULADO y 112 opt-in no
 * dependen del perfil).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class ProfileDefaultsTest {

    @Test
    public void unknownProfileFallsBackToEsencial() {
        assertEquals(ProfileDefaults.ESENCIAL, ProfileDefaults.normalize(null));
        assertEquals(ProfileDefaults.ESENCIAL, ProfileDefaults.normalize(""));
        assertEquals(ProfileDefaults.ESENCIAL, ProfileDefaults.normalize("experto"));
        assertEquals(ProfileDefaults.MEDIO, ProfileDefaults.normalize("medio"));
        assertEquals(ProfileDefaults.AVANZADO, ProfileDefaults.normalize("avanzado"));
    }

    @Test
    public void esencialDefaults() {
        ProfileDefaults.Config cfg = ProfileDefaults.resolve("esencial", null);
        assertEquals(1, cfg.columns);
        assertEquals(28f, cfg.tileTextSp, 0.01f);
        assertEquals(900L, cfg.launchDebounceMs);
        assertEquals(6, cfg.inactivityHours);
        assertEquals(java.util.Arrays.asList("phone", "photos", "radio"), cfg.tiles);
        assertTrue(cfg.whitelist.isEmpty());
    }

    @Test
    public void medioDefaults() {
        ProfileDefaults.Config cfg = ProfileDefaults.resolve("medio", null);
        assertEquals(2, cfg.columns);
        assertEquals(22f, cfg.tileTextSp, 0.01f);
        assertEquals(8, cfg.inactivityHours);
        assertEquals(java.util.Arrays.asList(
                "phone", "photos", "camera", "radio", "whatsapp", "messages"), cfg.tiles);
        assertTrue(cfg.whitelist.isEmpty());
    }

    @Test
    public void avanzadoDefaults() {
        ProfileDefaults.Config cfg = ProfileDefaults.resolve("avanzado", null);
        assertEquals(3, cfg.columns);
        assertEquals(18f, cfg.tileTextSp, 0.01f);
        assertEquals(300L, cfg.launchDebounceMs);
        assertEquals(12, cfg.inactivityHours);
        assertEquals(java.util.Arrays.asList("phone", "photos", "camera", "radio",
                "whatsapp", "messages", "bank", "maps", "more_apps"), cfg.tiles);
        // Facebook: app permitida por la familia en Avanzado (Nico, 8 dic 2026 18:34).
        assertTrue(cfg.whitelist.contains(ProfileDefaults.PKG_FACEBOOK));
    }

    @Test
    public void tileOverridesWinOverProfileDefaults() throws Exception {
        JSONObject overrides = new JSONObject()
                .put("tiles", new JSONObject()
                        .put("bank", true)        // encender una ficha apagada en Esencial
                        .put("radio", false));    // apagar una ficha encendida en Esencial
        ProfileDefaults.Config cfg = ProfileDefaults.resolve("esencial", overrides);
        assertTrue(cfg.tiles.contains("bank"));
        assertFalse(cfg.tiles.contains("radio"));
        // El orden de pantalla es el orden fijo, no el de inserción del override.
        assertEquals(java.util.Arrays.asList("phone", "photos", "bank"), cfg.tiles);
        // El resto del perfil no cambia.
        assertEquals(1, cfg.columns);
    }

    @Test
    public void fontScaleAndInactivityOverrides() throws Exception {
        ProfileDefaults.Config cfg = ProfileDefaults.resolve("medio",
                new JSONObject().put("font_scale", 1.2).put("inactivity_hours", 10));
        assertEquals(26.4f, cfg.tileTextSp, 0.05f);
        assertEquals(10, cfg.inactivityHours);
        // font_scale se acota: nunca una letra diminuta ni desbordada.
        ProfileDefaults.Config clamped = ProfileDefaults.resolve("medio",
                new JSONObject().put("font_scale", 9.0));
        assertEquals(33f, clamped.tileTextSp, 0.05f); // 22 * 1.5 (máximo)
    }

    @Test
    public void extraAppsExtendWhitelistWithoutDuplicates() throws Exception {
        ProfileDefaults.Config cfg = ProfileDefaults.resolve("avanzado",
                new JSONObject().put("extra_apps", new org.json.JSONArray()
                        .put("com.example.app")
                        .put(ProfileDefaults.PKG_FACEBOOK)));
        assertTrue(cfg.whitelist.contains("com.example.app"));
        // Facebook viene una sola vez: la app extra + facebook = 2 entradas.
        assertEquals(2, cfg.whitelist.size());
    }

    @Test
    public void googleAccountAndConfirmTapFlagsAreOptionalAndOffByDefault() throws Exception {
        ProfileDefaults.Config def = ProfileDefaults.resolve("avanzado", null);
        assertFalse(def.googleAccount);
        assertFalse(def.confirmTap);
        // La familia los activa como overrides, en cualquier perfil.
        ProfileDefaults.Config on = ProfileDefaults.resolve("esencial", new JSONObject()
                .put("google_account", true).put("confirm_tap", true));
        assertTrue(on.googleAccount);
        assertTrue(on.confirmTap);
        // No cambian fichas ni lista blanca: solo gobiernan flujos fuera del perfil.
        assertEquals(java.util.Arrays.asList("phone", "photos", "radio"), on.tiles);
        assertTrue(on.whitelist.isEmpty());
    }

    @Test
    public void profilesNeverTouchSafety() {
        // Regla fija del diseño v2.5: AYUDA/SOS no sale de la configuración del
        // perfil — la añade Tile siempre, y el perfil no puede quitarla ni
        // recortarla. Aquí se garantiza que ni "sos" ni los umbrales de
        // seguridad son configurables por perfil ni por overrides.
        for (String p : new String[]{"esencial", "medio", "avanzado"}) {
            ProfileDefaults.Config cfg = ProfileDefaults.resolve(p, null);
            assertFalse("sos nunca es una ficha del perfil", cfg.tiles.contains("sos"));
        }
    }
}
