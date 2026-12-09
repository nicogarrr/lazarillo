package org.lazarillo.os.alerts;

import android.content.Context;
import android.util.Log;

import org.lazarillo.os.LazarilloStore;
import org.json.JSONArray;
import org.json.JSONObject;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Canal REAL configurable de avisos (9 dic 2026): webhook HTTPS y/o tema
 * ntfy, elegidos por aprovisionamiento (alert_webhook_url,
 * alert_webhook_token, alert_ntfy_topic). Sin configuración es un no-op:
 * los avisos siguen quedando solo en elder_alert_messages para consulta
 * manual. NO implementa FCM/APNs (no hay credenciales): el webhook/ntfy es
 * el canal real disponible hoy; FCM queda pendiente.
 *
 * Nunca escribe URL, token ni cuerpo en los logs. Timeout corto y thread de
 * fondo: el motor puede llamarlo desde el hilo principal sin bloquearlo.
 */
public final class AlertWebhook {
    private static final String TAG = "LazarilloWebhook";
    private static final String NTFY_BASE = "https://ntfy.sh/";
    private static final int CONNECT_TIMEOUT_MS = 5000;
    private static final int READ_TIMEOUT_MS = 8000;

    private AlertWebhook() {}

    /** POST mínimo inyectable por tests; devuelve el código HTTP (0 = fallo). */
    public interface Http {
        int post(String url, String body, String bearer) throws Exception;
    }

    private static volatile Http httpHook;
    private static volatile boolean synchronousForTests;

    /** Solo tests: HTTP falso y ejecución síncrona (sin hilos). */
    public static void setHttpHookForTests(Http hook, boolean synchronous) {
        httpHook = hook;
        synchronousForTests = synchronous;
    }

    private static final ExecutorService EXEC = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "alert-webhook");
        t.setDaemon(true);
        return t;
    });

    public static boolean configured(Context c) {
        return LazarilloStore.alertWebhookUrl(c).trim().startsWith("https://")
                || !LazarilloStore.alertNtfyTopic(c).trim().isEmpty();
    }

    /** Texto para el panel: sin prometer entrega ni sustituir la consulta manual. */
    public static String estadoTexto(Context c) {
        boolean web = LazarilloStore.alertWebhookUrl(c).trim().startsWith("https://");
        boolean ntfy = !LazarilloStore.alertNtfyTopic(c).trim().isEmpty();
        if (!web && !ntfy) {
            return "Canal real de avisos: no configurado. Solo quedan en el registro de la app Familia.";
        }
        StringBuilder b = new StringBuilder("Canal real de avisos: configurado (");
        if (web) b.append("webhook");
        if (web && ntfy) b.append(" + ");
        if (ntfy) b.append("ntfy");
        b.append("). Entrega best-effort; no sustituye una llamada.");
        return b.toString();
    }

    /** Encola el envío de los mensajes nuevos. No-op sin canal configurado. */
    public static void dispatch(Context c, List<AlertEngine.Message> messages) {
        if (c == null || messages == null || messages.isEmpty() || !configured(c)) return;
        final Context app = c.getApplicationContext();
        for (final AlertEngine.Message m : messages) {
            if (m == null) continue;
            Runnable job = () -> {
                try {
                    send(app, m);
                } catch (RuntimeException ignored) {
                    // El canal real nunca puede tumbar el motor de alertas.
                }
            };
            if (synchronousForTests) {
                job.run();
            } else {
                EXEC.execute(job);
            }
        }
    }

    /** Envía un mensaje por todos los canales configurados. Nunca lanza. */
    static boolean send(Context c, AlertEngine.Message m) {
        String webUrl = LazarilloStore.alertWebhookUrl(c).trim();
        // Solo HTTPS: una URL http guardada a mano no se usa nunca.
        if (!webUrl.isEmpty() && !webUrl.startsWith("https://")) webUrl = "";
        String topic = LazarilloStore.alertNtfyTopic(c).trim();
        String token = LazarilloStore.alertWebhookToken(c);
        boolean any = false;
        boolean ok = true;
        if (!webUrl.isEmpty()) {
            any = true;
            ok &= post(webUrl, webhookBody(c, m), token);
        }
        if (!topic.isEmpty()) {
            any = true;
            ok &= post(NTFY_BASE + topic, ntfyText(m), token);
        }
        return any && ok;
    }

    private static String webhookBody(Context c, AlertEngine.Message m) {
        try {
            JSONObject o = new JSONObject();
            o.put("elder_id", LazarilloStore.elderId(c));
            o.put("elder_name", LazarilloStore.elderName(c));
            o.put("alerta_id", m.alertaId == null ? "" : m.alertaId);
            o.put("nivel", m.nivel == null ? "" : m.nivel);
            o.put("accion", m.accion == null ? "" : m.accion);
            JSONArray dest = new JSONArray();
            if (m.destinatarios != null) {
                for (String d : m.destinatarios) dest.put(d);
            }
            o.put("destinatarios", dest);
            o.put("texto", m.texto == null ? "" : m.texto);
            o.put("certeza", m.certeza == null ? "" : m.certeza);
            o.put("fall", m.fall == null ? "" : m.fall);
            o.put("occurred_at", Instant.ofEpochSecond(m.t).toString());
            return o.toString();
        } catch (Exception e) {
            // Claves y valores constantes o de texto: no debería ocurrir.
            return "{}";
        }
    }

    private static String ntfyText(AlertEngine.Message m) {
        String texto = m.texto == null ? "" : m.texto;
        String nivel = m.nivel == null ? "" : m.nivel;
        return (nivel.isEmpty() ? "" : "[" + nivel + "] ") + texto;
    }

    private static boolean post(String urlStr, String body, String bearer) {
        Http hook = httpHook;
        if (hook != null) {
            try {
                int code = hook.post(urlStr, body, bearer);
                return code >= 200 && code < 300;
            } catch (Exception e) {
                // Sin URL/token/cuerpo en el log: solo el tipo de fallo.
                Log.w(TAG, "canal de avisos falló: " + e.getClass().getSimpleName());
                return false;
            }
        }
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(urlStr).openConnection();
            conn.setConnectTimeout(CONNECT_TIMEOUT_MS);
            conn.setReadTimeout(READ_TIMEOUT_MS);
            conn.setRequestMethod("POST");
            conn.setInstanceFollowRedirects(false);
            conn.setDoOutput(true);
            boolean ntfy = urlStr.startsWith(NTFY_BASE);
            conn.setRequestProperty("Content-Type",
                    ntfy ? "text/plain; charset=utf-8" : "application/json; charset=utf-8");
            if (bearer != null && !bearer.isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + bearer);
            }
            if (ntfy) {
                conn.setRequestProperty("Title", "LazarilloOS");
                conn.setRequestProperty("Tags", "warning");
            }
            try (OutputStream os = conn.getOutputStream()) {
                os.write(body.getBytes(StandardCharsets.UTF_8));
            }
            int code = conn.getResponseCode();
            return code >= 200 && code < 300;
        } catch (Exception e) {
            // Nunca se registra la URL (puede contener el tema) ni el token.
            Log.w(TAG, "canal de avisos falló: " + e.getClass().getSimpleName());
            return false;
        } finally {
            if (conn != null) {
                try { conn.disconnect(); } catch (RuntimeException ignored) {}
            }
        }
    }
}
