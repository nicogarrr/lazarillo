package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import java.util.ArrayList;
import java.util.List;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)  // org.json real (los stubs de android.jar lanzan RuntimeException)
@Config(sdk = 34)
/**
 * Mejora 2b: sesión Supabase Auth del móvil del mayor, sin red ni claves reales
 * (Transport y reloj inyectados; el Transport falso simula el endpoint).
 */
public class SupabaseAuthTest {

    private static final class FakeStore implements SupabaseAuth.SessionStore {
        String access = "", refresh = "", email = "movil-carmen@familia.example",
                password = "clave-simulada", base = "https://proyecto.supabase.co", key = "anon-simulada";
        long expiresAt;
        int saves, clears;
        @Override public String baseUrl() { return base; }
        @Override public String apiKey() { return key; }
        @Override public String email() { return email; }
        @Override public String password() { return password; }
        @Override public String accessToken() { return access; }
        @Override public String refreshToken() { return refresh; }
        @Override public long expiresAt() { return expiresAt; }
        @Override public void save(String a, String r, long exp) {
            access = a; refresh = r; expiresAt = exp; saves++;
        }
        @Override public void clear() { access = ""; refresh = ""; expiresAt = 0; clears++; }
    }

    private static final class Call {
        final String url, apiKey, body;
        Call(String url, String apiKey, String body) { this.url = url; this.apiKey = apiKey; this.body = body; }
    }

    /** Transport guionizado: una respuesta (o error) por llamada, en orden. */
    private static final class FakeTransport implements SupabaseAuth.Transport {
        final List<Call> calls = new ArrayList<>();
        final List<Object> script = new ArrayList<>();  // String body o AuthException
        FakeTransport respond(String body) { script.add(body); return this; }
        FakeTransport fail(String msg) { script.add(new SupabaseAuth.AuthException(msg)); return this; }
        @Override public String post(String url, String apiKey, String jsonBody) throws SupabaseAuth.AuthException {
            calls.add(new Call(url, apiKey, jsonBody));
            Object next = script.isEmpty() ? "{}" : script.remove(0);
            if (next instanceof SupabaseAuth.AuthException) throw (SupabaseAuth.AuthException) next;
            return (String) next;
        }
    }

    private static SupabaseAuth.Clock clockAt(long t) { return () -> t; }

    private static String tokenJson(String access, String refresh, long expiresIn) {
        return "{\"access_token\":\"" + access + "\",\"refresh_token\":\"" + refresh
                + "\",\"expires_in\":" + expiresIn + ",\"token_type\":\"bearer\"}";
    }

    @Test
    public void freshLoginPostsPasswordGrantAndSavesSession() throws Exception {
        FakeStore s = new FakeStore();
        FakeTransport t = new FakeTransport().respond(tokenJson("AT1", "RT1", 3600));
        String token = SupabaseAuth.bearerToken(s, t, clockAt(1_000_000L));
        assertEquals("AT1", token);
        assertEquals(1, t.calls.size());
        Call c = t.calls.get(0);
        assertTrue(c.url.startsWith("https://proyecto.supabase.co/auth/v1/token?grant_type=password"));
        assertTrue(c.body.contains("movil-carmen@familia.example"));
        assertEquals("anon-simulada", c.apiKey);
        assertEquals("AT1", s.access);
        assertEquals("RT1", s.refresh);
        assertEquals(1_000_000L + 3600L, s.expiresAt);
        assertEquals(1, s.saves);
    }

    @Test
    public void validTokenIsReusedWithoutNetwork() throws Exception {
        FakeStore s = new FakeStore();
        s.save("AT-OLD", "RT-OLD", 1_000_000L + 3600L);
        FakeTransport t = new FakeTransport();
        String token = SupabaseAuth.bearerToken(s, t, clockAt(1_000_000L));
        assertEquals("AT-OLD", token);
        assertEquals(0, t.calls.size());
    }

    @Test
    public void expiredTokenRefreshes() throws Exception {
        FakeStore s = new FakeStore();
        s.save("AT-OLD", "RT-OLD", 1_000_000L);  // caducado respecto al reloj
        FakeTransport t = new FakeTransport().respond(tokenJson("AT2", "RT2", 3600));
        String token = SupabaseAuth.bearerToken(s, t, clockAt(1_000_030L));
        assertEquals("AT2", token);
        assertEquals(1, t.calls.size());
        assertTrue(t.calls.get(0).url.contains("grant_type=refresh_token"));
        assertTrue(t.calls.get(0).body.contains("RT-OLD"));
        assertEquals("AT2", s.access);
    }

    @Test
    public void failedRefreshFallsBackToPasswordLogin() throws Exception {
        FakeStore s = new FakeStore();
        s.save("AT-OLD", "RT-OLD", 1_000_000L);
        FakeTransport t = new FakeTransport()
                .fail("auth HTTP 400")
                .respond(tokenJson("AT3", "RT3", 3600));
        String token = SupabaseAuth.bearerToken(s, t, clockAt(1_000_030L));
        assertEquals("AT3", token);
        assertEquals(2, t.calls.size());
        assertTrue(t.calls.get(0).url.contains("grant_type=refresh_token"));
        assertTrue(t.calls.get(1).url.contains("grant_type=password"));
        assertTrue("la sesión vieja se limpia al fallar el refresh", s.clears >= 1);
    }

    @Test
    public void loginFailureIsLoudAndLeavesNoSession() {
        FakeStore s = new FakeStore();
        FakeTransport t = new FakeTransport().fail("auth HTTP 400");
        try {
            SupabaseAuth.bearerToken(s, t, clockAt(0L));
            fail("debía lanzar AuthException");
        } catch (SupabaseAuth.AuthException expected) {
            assertEquals("", s.accessToken());
        }
    }

    @Test
    public void missingCredentialsFailLoudly() {
        FakeStore s = new FakeStore();
        s.email = "";
        FakeTransport t = new FakeTransport();
        try {
            SupabaseAuth.bearerToken(s, t, clockAt(0L));
            fail("debía lanzar AuthException");
        } catch (SupabaseAuth.AuthException expected) {
            assertEquals(0, t.calls.size());
        }
    }

    @Test
    public void responseWithoutAccessTokenFailsLoudly() {
        FakeStore s = new FakeStore();
        FakeTransport t = new FakeTransport().respond("{\"token_type\":\"bearer\"}");
        try {
            SupabaseAuth.bearerToken(s, t, clockAt(0L));
            fail("debía lanzar AuthException");
        } catch (SupabaseAuth.AuthException expected) {
            assertEquals("", s.accessToken());
        }
    }
}
