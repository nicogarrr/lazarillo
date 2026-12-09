package org.lazarillo.os;

import android.content.Context;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Supabase Auth session for the elder's phone (mejora 2b). Since migration 004 the
 * anon key alone reads and writes nothing: the phone signs in as its 'device' user
 * (email + password from provisioning, see .env.example) and every REST call carries
 * the session access token. The anon key stays only in the apikey header.
 *
 * Zero new dependencies, blocking (call it from a background thread, like the sync),
 * and it never logs the password, tokens, host or email.
 *
 * The core (bearerToken(SessionStore, Transport, Clock)) is fully injectable so the
 * host tests run without Android, network or real keys.
 */
public final class SupabaseAuth {
    private SupabaseAuth() {}

    /** Auth failed loudly; the caller decides (the sync reports and skips, never crashes). */
    public static final class AuthException extends Exception {
        AuthException(String message) { super(message); }
    }

    /** One HTTPS POST to Supabase Auth; returns the JSON body or throws AuthException. */
    public interface Transport {
        String post(String url, String apiKey, String jsonBody) throws AuthException;
    }

    public interface Clock {
        long nowSeconds();
    }

    /** Where the session and the device credentials live. */
    public interface SessionStore {
        String baseUrl();
        String apiKey();
        String email();
        String password();
        String accessToken();
        String refreshToken();
        long expiresAt();          // epoch seconds; 0 = no session
        void save(String accessToken, String refreshToken, long expiresAt);
        void clear();
    }

    /** True when the phone has a device user configured (post-004 mode). */
    public static boolean isConfigured(Context c) {
        return !LazarilloStore.supabaseUrl(c).isEmpty() && !LazarilloStore.deviceEmail(c).isEmpty();
    }

    /**
     * A valid access token for this phone's device user, or null when no device user
     * is configured (legacy mode against a pre-004 backend; the caller warns loudly).
     */
    public static synchronized String bearerToken(Context c) throws AuthException {
        if (!isConfigured(c)) return null;
        return bearerToken(new AndroidStore(c), HTTP_TRANSPORT,
                () -> System.currentTimeMillis() / 1000L);
    }

    // ------------------------------------------------------------------ core

    static synchronized String bearerToken(SessionStore s, Transport t, Clock clock)
            throws AuthException {
        long now = clock.nowSeconds();
        String at = s.accessToken();
        if (at != null && !at.isEmpty() && s.expiresAt() - 60 > now) {
            return at;
        }
        String rt = s.refreshToken();
        if (rt != null && !rt.isEmpty()) {
            try {
                return refresh(s, t, clock);
            } catch (AuthException e) {
                s.clear();  // refresh muerto: login de contraseña completo
            }
        }
        return login(s, t, clock);
    }

    /** Invalida la sesión guardada (p. ej. al cambiar de usuario device). */
    public static synchronized void signOut(Context c) {
        new AndroidStore(c).clear();
    }

    private static String login(SessionStore s, Transport t, Clock clock) throws AuthException {
        if (s.baseUrl().isEmpty() || s.email().isEmpty() || s.password().isEmpty()) {
            throw new AuthException("sin usuario device configurado (email/password)");
        }
        try {
            JSONObject body = new JSONObject();
            body.put("email", s.email());
            body.put("password", s.password());
            String raw = t.post(s.baseUrl() + "/auth/v1/token?grant_type=password",
                    s.apiKey(), body.toString());
            return parseAndSave(s, raw, clock);
        } catch (AuthException e) {
            throw e;
        } catch (Exception e) {
            throw new AuthException("login device: " + e.getClass().getSimpleName());
        }
    }

    private static String refresh(SessionStore s, Transport t, Clock clock) throws AuthException {
        try {
            JSONObject body = new JSONObject();
            body.put("refresh_token", s.refreshToken());
            String raw = t.post(s.baseUrl() + "/auth/v1/token?grant_type=refresh_token",
                    s.apiKey(), body.toString());
            return parseAndSave(s, raw, clock);
        } catch (AuthException e) {
            throw e;
        } catch (Exception e) {
            throw new AuthException("refresh device: " + e.getClass().getSimpleName());
        }
    }

    private static String parseAndSave(SessionStore s, String raw, Clock clock) throws AuthException {
        try {
            JSONObject o = new JSONObject(raw);
            String access = o.optString("access_token", "");
            if (access.isEmpty()) throw new AuthException("auth sin access_token");
            String refresh = o.optString("refresh_token", "");
            long expiresIn = o.optLong("expires_in", 3600L);
            s.save(access, refresh.isEmpty() ? s.refreshToken() : refresh,
                    clock.nowSeconds() + expiresIn);
            return access;
        } catch (AuthException e) {
            throw e;
        } catch (Exception e) {
            throw new AuthException("respuesta de auth no válida");
        }
    }

    // -------------------------------------------------------------- android glue

    private static final class AndroidStore implements SessionStore {
        private final Context c;
        AndroidStore(Context c) { this.c = c.getApplicationContext(); }
        @Override public String baseUrl() { return LazarilloStore.supabaseUrl(c); }
        @Override public String apiKey() { return LazarilloStore.supabaseAnonKey(c); }
        @Override public String email() { return LazarilloStore.deviceEmail(c); }
        @Override public String password() { return LazarilloStore.devicePassword(c); }
        @Override public String accessToken() { return LazarilloStore.authAccessToken(c); }
        @Override public String refreshToken() { return LazarilloStore.authRefreshToken(c); }
        @Override public long expiresAt() { return LazarilloStore.authExpiresAt(c); }
        @Override public void save(String a, String r, long exp) { LazarilloStore.setAuthSession(c, a, r, exp); }
        @Override public void clear() { LazarilloStore.clearAuthSession(c); }
    }

    private static final Transport HTTP_TRANSPORT = (url, apiKey, jsonBody) -> {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(15000);
            conn.setRequestMethod("POST");
            conn.setRequestProperty("apikey", apiKey);
            conn.setRequestProperty("Content-Type", "application/json");
            conn.setDoOutput(true);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(jsonBody.getBytes(StandardCharsets.UTF_8));
            }
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
            StringBuilder sb = new StringBuilder();
            if (is != null) {
                try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                }
            }
            if (code < 200 || code >= 300) {
                // Never log the URL (carries the host) or the body (carries credentials).
                throw new AuthException("auth HTTP " + code);
            }
            return sb.toString();
        } catch (AuthException e) {
            throw e;
        } catch (Exception e) {
            throw new AuthException("auth red: " + e.getClass().getSimpleName());
        } finally {
            if (conn != null) conn.disconnect();
        }
    };
}
