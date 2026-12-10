package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.List;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Lista dinámica del kiosk (9 dic 2026): las extra_apps de la familia entran
 * en el LockTask (arregla la inconsistencia de Facebook: permitida en el
 * perfil Avanzado pero fuera del kiosk y oculta como bloatware) y Play Store
 * no entra NUNCA, aunque la familia la añada por error.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class KioskPackagesTest {

    @Test
    public void basePackagesAlwaysPresent() {
        List<String> kiosk = KioskPackages.resolve(null);
        assertTrue(kiosk.contains("org.lazarillo.os"));
        assertTrue(kiosk.contains("com.whatsapp"));
        assertTrue(kiosk.contains("com.android.phone"));
        assertEquals(KioskPackages.BASE.length, kiosk.size());
    }

    @Test
    public void emptyOverridesGiveBaseOnly() {
        assertEquals(KioskPackages.BASE.length, KioskPackages.resolve(new JSONObject()).size());
    }

    @Test
    public void familyExtraAppsJoinTheKiosk() {
        JSONObject overrides;
        try {
            overrides = new JSONObject().put("extra_apps",
                    new JSONArray().put("com.facebook.katana").put("es.ejemplo.sanidad"));
        } catch (org.json.JSONException e) {
            throw new AssertionError(e);
        }
        List<String> kiosk = KioskPackages.resolve(overrides);
        // La inconsistencia del 9 dic: Facebook permitida por la familia DEBE abrirse en el kiosk.
        assertTrue(kiosk.contains("com.facebook.katana"));
        assertTrue(kiosk.contains("es.ejemplo.sanidad"));
        assertEquals(KioskPackages.BASE.length + 2, kiosk.size());
    }

    @Test
    public void playStoreNeverEntersEvenIfFamilyAddsIt() {
        JSONObject overrides;
        try {
            overrides = new JSONObject().put("extra_apps",
                    new JSONArray().put(KioskPackages.PKG_PLAY_STORE));
        } catch (org.json.JSONException e) {
            throw new AssertionError(e);
        }
        // Con la tienda dentro del kiosk el mayor podría instalar cualquier cosa.
        assertFalse(KioskPackages.resolve(overrides).contains(KioskPackages.PKG_PLAY_STORE));
    }

    @Test
    public void invalidEntriesAreSkipped() {
        JSONObject overrides;
        try {
            overrides = new JSONObject().put("extra_apps", new JSONArray()
                    .put("")
                    .put("   ")
                    .put("sinpunto")
                    .put("https://ejemplo.com/app")
                    .put("..\\raro")
                    .put("com.valida.app"));
        } catch (org.json.JSONException e) {
            throw new AssertionError(e);
        }
        List<String> kiosk = KioskPackages.resolve(overrides);
        assertEquals(KioskPackages.BASE.length + 1, kiosk.size());
        assertTrue(kiosk.contains("com.valida.app"));
    }

    @Test
    public void systemEscapeHatchesNeverEnterEither() {
        JSONObject overrides;
        try {
            overrides = new JSONObject().put("extra_apps", new JSONArray()
                    .put("com.android.settings")
                    .put("com.google.android.packageinstaller")
                    .put("com.android.packageinstaller")
                    .put("com.android.launcher3")
                    .put("com.miui.home")
                    .put("com.sec.android.app.launcher")
                    .put("es.valida.app"));
        } catch (org.json.JSONException e) {
            throw new AssertionError(e);
        }
        List<String> kiosk = KioskPackages.resolve(overrides);
        // Ajustes, instaladores de APK y launchers OEM son puertas de escape del
        // blindaje: DENIED los saca aunque la familia los añada a extra_apps.
        assertFalse(kiosk.contains("com.android.settings"));
        assertFalse(kiosk.contains("com.google.android.packageinstaller"));
        assertFalse(kiosk.contains("com.android.packageinstaller"));
        assertFalse(kiosk.contains("com.android.launcher3"));
        assertFalse(kiosk.contains("com.miui.home"));
        assertFalse(kiosk.contains("com.sec.android.app.launcher"));
        assertTrue(kiosk.contains("es.valida.app"));
    }

    @Test
    public void onlyInstalledPackagesEnterTheKiosk() {
        // P1 (9 dic 2026): setLockTaskPackages con un paquete ausente puede
        // invalidar la lista del kiosk. El filtro deja solo los instalados.
        JSONObject overrides;
        try {
            overrides = new JSONObject().put("extra_apps",
                    new JSONArray().put("com.instalada.app").put("com.ausente.app"));
        } catch (org.json.JSONException e) {
            throw new AssertionError(e);
        }
        List<String> kiosk = KioskPackages.resolve(overrides, pkg ->
                pkg.equals("org.lazarillo.os")
                        || pkg.equals("com.android.phone")
                        || pkg.equals("com.instalada.app"));
        assertTrue(kiosk.contains("org.lazarillo.os"));
        assertTrue(kiosk.contains("com.android.phone"));
        assertTrue(kiosk.contains("com.instalada.app"));
        assertFalse("los paquetes BASE ausentes no se pasan al kiosk",
                kiosk.contains("com.whatsapp"));
        assertFalse("una extra_app ausente no se pasa al kiosk",
                kiosk.contains("com.ausente.app"));
    }

    @Test
    public void entriesAreTrimmedAndNeverDuplicated() {
        JSONObject overrides;
        try {
            overrides = new JSONObject().put("extra_apps", new JSONArray()
                    .put("  com.valida.app  ")
                    .put("com.valida.app")
                    .put("com.whatsapp")); // ya está en la base
        } catch (org.json.JSONException e) {
            throw new AssertionError(e);
        }
        List<String> kiosk = KioskPackages.resolve(overrides);
        assertEquals(KioskPackages.BASE.length + 1, kiosk.size());
        int count = 0;
        for (String p : kiosk) if ("com.whatsapp".equals(p)) count++;
        assertEquals(1, count);
    }
}
