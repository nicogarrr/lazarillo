package org.lazarillo.familia;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Supabase Auth session for the family app (mejora 2b, mirror of the elder app one).
 * Since migration 004 the anon key alone reads and writes nothing: the family member
 * signs in with their Supabase Auth user (email + password) and every REST call carries
 * the session access token. The anon key stays only in the apikey header.
 *
 * Zero new dependencies, blocking (call it from a background thread, like the sync),
 * and it never logs the password, tokens, host or email.
 *
 * The core (bearerToken(SessionStore, Transport, Clock)) is fully injectable so the
 * host tests run without Android, network or real keys.
 */
final class SupabaseAuth {
    private SupabaseAuth() {}

    /** Auth failed loudly; the caller decides (CloudClient returns it as a connection error). */
    static final class AuthException extends Exception {
        AuthException(String message) { super(message); }
    }

    /** One HTTPS POST to Supabase Auth; returns the JSON body or throws AuthException. */
    interface Transport {
        String post(String url, String apiKey, String jsonBody) throws AuthException;
    }

    interface Clock {
        long nowSeconds();
    }

    /** Where the session and the login live. */
    interface SessionStore {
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

    /**
     * A valid access token for the family member's user.
     * Reuses the stored token while it has more than 60 s of life, refreshes it when
     * it expired, and falls back to a full password login when the refresh is dead.
     */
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

    /** Invalida la sesión guardada (p. ej. al desconectar la nube o cambiar de usuario). */
    static void signOut(Context c) {
        prefs(c).edit().remove(K_ACCESS).remove(K_REFRESH).remove(K_EXPIRES).apply();
    }

    /** Token guardado, sin red ni refresco: para leer el claim sub sin bloquear la UI. */
    static String cachedAccessToken(Context c) {
        return readSecret(prefs(c), K_ACCESS);
    }

    private static String login(SessionStore s, Transport t, Clock clock) throws AuthException {
        if (s.baseUrl().isEmpty() || s.email().isEmpty() || s.password().isEmpty()) {
            throw new AuthException("sin usuario configurado (email/password)");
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
            throw new AuthException("login: " + e.getClass().getSimpleName());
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
            throw new AuthException("refresh: " + e.getClass().getSimpleName());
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

    private static final String PREFS = "familia_auth";
    private static final String K_ACCESS = "access";
    private static final String K_REFRESH = "refresh";
    private static final String K_EXPIRES = "expires";

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** Tokens cifrados con SecretCrypto; lo que quedó en texto plano se migra al leer. */
    private static String readSecret(SharedPreferences p, String key) {
        String raw = p.getString(key, "");
        if (raw.isEmpty()) return "";
        if (!SecretCrypto.isEncrypted(raw)) {
            p.edit().putString(key, SecretCrypto.encrypt(raw)).apply();
            return raw;
        }
        return SecretCrypto.decrypt(raw);
    }

    private static void writeSecret(SharedPreferences p, String key, String value) {
        if (value == null || value.isEmpty()) {
            p.edit().remove(key).apply();
        } else {
            p.edit().putString(key, SecretCrypto.encrypt(value)).apply();
        }
    }

    /**
     * Session storage on this phone. The login (url/key/email/password) comes from
     * FamilyStore at call time so it always matches the configured cloud; only the
     * tokens live in these prefs.
     */
    static final class AndroidStore implements SessionStore {
        private final SharedPreferences prefs;
        private final String base, key, email, password;
        AndroidStore(Context c, String base, String key, String email, String password) {
            this.prefs = prefs(c);
            this.base = base == null ? "" : base;
            this.key = key == null ? "" : key;
            this.email = email == null ? "" : email;
            this.password = password == null ? "" : password;
        }
        @Override public String baseUrl() { return base; }
        @Override public String apiKey() { return key; }
        @Override public String email() { return email; }
        @Override public String password() { return password; }
        @Override public String accessToken() { return readSecret(prefs, K_ACCESS); }
        @Override public String refreshToken() { return readSecret(prefs, K_REFRESH); }
        @Override public long expiresAt() { return prefs.getLong(K_EXPIRES, 0L); }
        @Override public void save(String a, String r, long exp) {
            writeSecret(prefs, K_ACCESS, a);
            writeSecret(prefs, K_REFRESH, r);
            prefs.edit().putLong(K_EXPIRES, exp).apply();
        }
        @Override public void clear() {
            prefs.edit().remove(K_ACCESS).remove(K_REFRESH).remove(K_EXPIRES).apply();
        }
    }

    static final Transport HTTP_TRANSPORT = (url, apiKey, jsonBody) -> {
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
