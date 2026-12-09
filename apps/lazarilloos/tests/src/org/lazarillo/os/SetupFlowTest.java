package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.List;

public class SetupFlowTest {

    @Test
    public void firstRunOnlyWithoutDeviceOwner() {
        assertTrue(SetupFlow.shouldShowFirstRun(false, false));
        assertFalse(SetupFlow.shouldShowFirstRun(true, false));
        assertFalse(SetupFlow.shouldShowFirstRun(false, true));
        assertFalse(SetupFlow.shouldShowFirstRun(true, true));
    }

    @Test
    public void simpleModeIsTheDefault() {
        assertEquals(SetupFlow.MODE_SIMPLE, SetupFlow.normalizeMode(null));
        assertEquals(SetupFlow.MODE_SIMPLE, SetupFlow.normalizeMode(""));
        assertEquals(SetupFlow.MODE_SIMPLE, SetupFlow.normalizeMode("otro"));
        assertEquals(SetupFlow.MODE_KIOSK, SetupFlow.normalizeMode(SetupFlow.MODE_KIOSK));
        assertEquals(SetupFlow.MODE_SIMPLE, SetupFlow.modeFor(false));
        assertEquals(SetupFlow.MODE_KIOSK, SetupFlow.modeFor(true));
    }

    @Test
    public void kioskNeedsDeviceOwner() {
        assertFalse(SetupFlow.isKioskAvailable(false));
        assertTrue(SetupFlow.isKioskAvailable(true));
        assertTrue(SetupFlow.showSimpleLimitBanner(false));
        assertFalse(SetupFlow.showSimpleLimitBanner(true));
    }

    @Test
    public void rolesNeedAndroid10() {
        assertFalse(SetupFlow.useRoleRequest(28));
        assertTrue(SetupFlow.useRoleRequest(29));
        assertTrue(SetupFlow.useRoleRequest(36));
    }

    @Test
    public void essentialPermissionsFollowTheApiLevel() {
        List<String> api28 = SetupFlow.essentialPermissions(28);
        assertTrue(api28.contains("android.permission.CALL_PHONE"));
        assertTrue(api28.contains("android.permission.READ_SMS"));
        assertFalse(api28.contains("android.permission.POST_NOTIFICATIONS"));
        assertFalse(api28.contains("android.permission.BLUETOOTH_SCAN"));

        List<String> api33 = SetupFlow.essentialPermissions(33);
        assertTrue(api33.contains("android.permission.BLUETOOTH_SCAN"));
        assertTrue(api33.contains("android.permission.POST_NOTIFICATIONS"));
    }

    @Test
    public void supabaseUrlIsHttpsOnly() {
        assertTrue(SetupFlow.validSupabaseUrl("https://casa.supabase.co"));
        assertTrue(SetupFlow.validSupabaseUrl("https://casa.supabase.co/"));
        assertFalse(SetupFlow.validSupabaseUrl("http://casa.supabase.co"));
        assertFalse(SetupFlow.validSupabaseUrl("http://localhost:54321"));
        assertFalse(SetupFlow.validSupabaseUrl("casa.supabase.co"));
        assertFalse(SetupFlow.validSupabaseUrl(""));
        assertFalse(SetupFlow.validSupabaseUrl(null));
    }

    @Test
    public void publicKeyRejectsPrivateMarkers() {
        assertTrue(SetupFlow.validPublicAnonKey("PUBLIC_ANON_KEY_1234567890"));
        assertFalse(SetupFlow.validPublicAnonKey(""));
        assertFalse(SetupFlow.validPublicAnonKey("corta"));
        assertFalse(SetupFlow.validPublicAnonKey("PUBLIC KEY WITH SPACES 123"));
        assertFalse(SetupFlow.validPublicAnonKey("service_role_1234567890"));
        assertFalse(SetupFlow.validPublicAnonKey("private_key_1234567890"));
    }

    @Test
    public void limitsBannerIsVisibleAndExplicit() {
        assertTrue(SetupFlow.limitsBannerText().contains("MODO SIMPLE"));
        assertTrue(SetupFlow.limitsBannerText().contains("SIN BLOQUEO"));
        assertTrue(SetupFlow.limitsExplanation().contains("kiosco"));
        assertEquals("simple", SetupFlow.modeLabel(""));
        assertEquals("kiosco", SetupFlow.modeLabel("kiosk"));
    }
}
