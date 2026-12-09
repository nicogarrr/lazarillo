package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.nio.charset.StandardCharsets;
import java.util.Base64;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class FamilyLinkPayloadTest {

    private static final String ANON = "PUBLIC_ANON_KEY_1234567890";

    private static String payload() {
        return FamilyLinkPayload.build("fam-1", "Familia García", "a1b2c3d4",
                "carmen-a1b2c3", "Carmen", "medio", "https://casa.supabase.co",
                ANON, "0123456789ab", 1765000000000L);
    }

    @Test
    public void payloadHasTheContractFields() throws Exception {
        JSONObject o = new JSONObject(payload());
        assertEquals(1, o.getInt("v"));
        assertEquals("lazarillo.family-link", o.getString("type"));
        assertEquals("fam-1", o.getString("family_id"));
        assertEquals("Familia García", o.getString("family_name"));
        assertEquals("a1b2c3d4", o.getString("invite_code"));
        assertEquals("carmen-a1b2c3", o.getString("elder_id"));
        assertEquals("Carmen", o.getString("elder_name"));
        assertEquals("medio", o.getString("profile"));
        assertEquals("https://casa.supabase.co", o.getString("supabase_url"));
        assertEquals(ANON, o.getString("supabase_anon_key"));
        assertEquals("0123456789ab", o.getString("device_claim_code"));
        assertEquals(1765000000000L, o.getLong("created_at"));
    }

    @Test
    public void deepLinkWrapsBase64UrlPayload() {
        String json = payload();
        String link = FamilyLinkPayload.deepLink(json);
        assertTrue(link.startsWith(FamilyLinkPayload.DEEP_LINK_PREFIX));
        String encoded = link.substring(FamilyLinkPayload.DEEP_LINK_PREFIX.length());
        assertFalse(encoded.contains("+"));
        assertFalse(encoded.contains("/"));
        assertFalse(encoded.contains("="));
        String decoded = new String(Base64.getUrlDecoder().decode(encoded), StandardCharsets.UTF_8);
        assertEquals(json, decoded);
    }

    @Test
    public void privateSecretsAreRejected() {
        String role = Base64.getUrlEncoder().withoutPadding().encodeToString(
                "{\"role\":\"service_role\"}".getBytes(StandardCharsets.UTF_8));
        String serviceRole = "eyJhbGciOiJub25lIn0." + role + ".firma";
        assertFalse(FamilyLinkPayload.isPublicAnonKey(serviceRole));
        assertTrue(FamilyLinkPayload.isPublicAnonKey(ANON));
        assertFalse(FamilyLinkPayload.isPublicAnonKey("service_role_1234567890"));
        assertFalse(FamilyLinkPayload.isPublicAnonKey("private_key_1234567890"));
    }

    @Test
    public void urlsAndProfilesAreNormalized() {
        assertTrue(FamilyLinkPayload.validSupabaseUrl("https://casa.supabase.co"));
        assertFalse(FamilyLinkPayload.validSupabaseUrl("http://casa.supabase.co"));
        assertEquals("esencial", FamilyLinkPayload.normalizeProfile("otro"));
        assertEquals("avanzado", FamilyLinkPayload.normalizeProfile("AVANZADO"));
    }

    @Test(expected = IllegalArgumentException.class)
    public void httpUrlIsRejected() {
        FamilyLinkPayload.build("fam-1", "F", "", "carmen", "Carmen", "esencial",
                "http://casa.supabase.co", ANON, "", 0L);
    }

    @Test(expected = IllegalArgumentException.class)
    public void serviceRoleKeyIsRejected() {
        FamilyLinkPayload.build("fam-1", "F", "", "carmen", "Carmen", "esencial",
                "https://casa.supabase.co", "service_role_1234567890", "", 0L);
    }
}
