package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;

/**
 * Minimal Supabase REST (PostgREST) client. BLOCKING: call it only from a background thread
 * (FamilyStore does this on its own executor). Never logs the key, the host or the body.
 */
final class CloudClient {
    private CloudClient() {}

    static final int TIMEOUT_MS = 15_000;

    /**
     * Post-004 (mejora 2b): provides the Supabase Auth session access token, or null in legacy
     * mode (no login configured). FamilyStore installs it once; request() consults it on every
     * call. When it throws, the request fails loudly as a connection error.
     */
    interface BearerProvider {
        String bearerToken() throws SupabaseAuth.AuthException;
    }
    static volatile BearerProvider bearerProvider;

    /**
     * Transporte HTTP inyectable (mismo patron que bearerProvider): en
     * produccion abre la conexion real; los tests instalan un fake en
     * proceso que captura metodo/ruta/cabeceras/cuerpo y devuelve
     * status/cuerpo sin socket (el loopback Java esta bloqueado en la VM
     * del banco local y un fake hace el banco verde sin asteriscos).
     * El fake NO prueba la red real ni TLS: eso sigue sin evidencia local.
     */
    interface Transport {
        HttpURLConnection open(URL url) throws IOException;
    }
    static volatile Transport transport = url -> (HttpURLConnection) url.openConnection();

    static final class Response {
        /** HTTP status, 0 when there was no answer. */
        final int status;
        /** Response body ("" when none). */
        final String body;
        /** Spanish reason when the request could not be made at all (no network, bad URL), else null. */
        final String error;

        Response(int status, String body, String error) {
            this.status = status;
            this.body = body == null ? "" : body;
            this.error = error;
        }

        boolean ok() {
            return error == null && status >= 200 && status < 300;
        }

        /** The body as a JSON array of rows; empty when it is not one (never throws). */
        JSONArray rows() {
            try {
                String b = body.trim();
                if (b.startsWith("[")) return new JSONArray(b);
            } catch (Exception ignored) {
                // fall through
            }
            return new JSONArray();
        }

        /** Row i as an object, or an empty object. */
        static JSONObject row(JSONArray rows, int i) {
            JSONObject o = rows.optJSONObject(i);
            return o != null ? o : new JSONObject();
        }
    }

    /**
     * One request to {baseUrl}/rest/v1/{path} (or {baseUrl}/functions/v1/... when path starts with "functions/").
     *
     * @param baseUrl  e.g. https://xxxx.supabase.co (no trailing slash)
     * @param key      anon or publishable key; sent as apikey, and also as Authorization Bearer when it
     *                 is a JWT (starts with "eyJ"). New sb_publishable_ keys go in apikey only.
     * @param method   GET, POST, PATCH or DELETE
     * @param path     table plus query, already URL-encoded, e.g. "elders?id=eq.manolo"
     * @param jsonBody request body or null
     * @param prefer   value of the Prefer header or null
     */
    static Response request(String baseUrl, String key, String method, String path, String jsonBody, String prefer) {
        HttpURLConnection conn = null;
        try {
            URL url;
            try {
                // Las Edge Functions (p. ej. emtusa-bus, mejora F) cuelgan de /functions/v1/.
                String prefix = path.startsWith("functions/") ? "/" : "/rest/v1/";
                url = new URL(baseUrl + prefix + path);
                if (!"https".equals(url.getProtocol()) && !"http".equals(url.getProtocol())) {
                    return new Response(0, "", "la dirección de la nube no es válida.");
                }
            } catch (java.net.MalformedURLException e) {
                return new Response(0, "", "la dirección de la nube no es válida.");
            }
            conn = transport.open(url);
            conn.setConnectTimeout(TIMEOUT_MS);
            conn.setReadTimeout(TIMEOUT_MS);
            conn.setUseCaches(false);
            conn.setRequestMethod(method);
            conn.setRequestProperty("apikey", key);
            String bearer = null;
            BearerProvider provider = bearerProvider;
            if (provider != null) {
                try {
                    bearer = provider.bearerToken();
                } catch (SupabaseAuth.AuthException e) {
                    return new Response(0, "", "no se pudo iniciar sesión en la nube (" + e.getMessage() + ").");
                }
            }
            if (bearer != null && !bearer.isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + bearer);
            } else if (key.startsWith("eyJ")) {
                // Legado pre-004: la anon key JWT iba también como Bearer.
                conn.setRequestProperty("Authorization", "Bearer " + key);
            }
            conn.setRequestProperty("Content-Type", "application/json");
            conn.setRequestProperty("Accept", "application/json");
            if (prefer != null) conn.setRequestProperty("Prefer", prefer);
            if (jsonBody != null) {
                conn.setDoOutput(true);
                byte[] bytes = jsonBody.getBytes(StandardCharsets.UTF_8);
                conn.setFixedLengthStreamingMode(bytes.length);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(bytes);
                }
            }
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
            return new Response(code, read(is), null);
        } catch (java.net.UnknownHostException e) {
            return new Response(0, "", "no hay conexión con la nube (no se encuentra el servidor).");
        } catch (java.net.SocketTimeoutException e) {
            return new Response(0, "", "no hay conexión con la nube (no contesta).");
        } catch (Exception e) {
            String why = e.getClass().getSimpleName();
            return new Response(0, "", "no hay conexión con la nube (" + why + ").");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static String read(InputStream is) {
        if (is == null) return "";
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
            char[] buf = new char[4096];
            int n;
            while ((n = br.read(buf)) > 0) sb.append(buf, 0, n);
        } catch (Exception ignored) {
            // partial body is fine
        }
        return sb.toString();
    }

    /** URL-encodes one query value (ids in eq./in. filters). */
    /**
     * Sube un objeto a Supabase Storage (POST binario, objeto nuevo) con la sesión de Familia.
     * path como "storage/v1/object/contact-photos/<ruta>". Nunca sobrescribe (sin x-upsert).
     */
    static Response uploadBinary(String baseUrl, String key, String path, byte[] data, String mime) {
        HttpURLConnection conn = null;
        try {
            if (!path.startsWith("storage/v1/object/")) return new Response(0, "", "ruta de subida no válida.");
            URL url = new URL(baseUrl + "/" + path);
            if (!"https".equals(url.getProtocol()) && !"http".equals(url.getProtocol())) {
                return new Response(0, "", "la dirección de la nube no es válida.");
            }
            conn = transport.open(url);
            conn.setConnectTimeout(TIMEOUT_MS);
            conn.setReadTimeout(TIMEOUT_MS);
            conn.setUseCaches(false);
            conn.setRequestMethod("POST");
            conn.setRequestProperty("apikey", key);
            String bearer = null;
            BearerProvider provider = bearerProvider;
            if (provider != null) {
                try {
                    bearer = provider.bearerToken();
                } catch (SupabaseAuth.AuthException e) {
                    return new Response(0, "", "no se pudo iniciar sesión en la nube (" + e.getMessage() + ").");
                }
            }
            if (bearer == null || bearer.isEmpty()) {
                return new Response(0, "", "hace falta iniciar sesión en la nube para subir fotos.");
            }
            conn.setRequestProperty("Authorization", "Bearer " + bearer);
            conn.setRequestProperty("Content-Type", mime);
            conn.setDoOutput(true);
            conn.setFixedLengthStreamingMode(data.length);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(data);
            }
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
            return new Response(code, read(is), null);
        } catch (java.net.UnknownHostException e) {
            return new Response(0, "", "no hay conexión con la nube (no se encuentra el servidor).");
        } catch (java.net.SocketTimeoutException e) {
            return new Response(0, "", "no hay conexión con la nube (no contesta).");
        } catch (Exception e) {
            return new Response(0, "", "no hay conexión con la nube (" + e.getClass().getSimpleName() + ").");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    static String enc(String v) {
        try {
            return URLEncoder.encode(v, "UTF-8");
        } catch (java.io.UnsupportedEncodingException e) {
            return v;
        }
    }
}
