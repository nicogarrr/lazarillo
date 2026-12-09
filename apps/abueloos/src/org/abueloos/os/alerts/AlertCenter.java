package org.abueloos.os.alerts;

import android.content.Context;

import org.abueloos.os.AbueloStore;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Singleton con el AlertEngine del móvil del mayor y su cola de salida
 * (mejora 5). La cola es local y simulada (SIMULADO): los mensajes a la
 * familia se suben a Supabase en una iteración posterior; hoy quedan
 * visibles en outbox() para la UI y los tests. Nada aquí contacta con nadie.
 *
 * Los destinatarios son etiquetas simbólicas por rol; la app real las
 * resolverá a canales cuando Nico lo autorice.
 */
public final class AlertCenter {
    private AlertCenter() {}

    private static AlertEngine engine;
    private static AlertEngine.Config cfgRef;   // viva: la identidad puede llegar después
    private static AlertEngine.SimulatedQueue outbox;
    private static String tag = "movil";

    public static synchronized AlertEngine engine(Context c) {
        if (engine == null) {
            AlertEngine.Config cfg = new AlertEngine.Config();
            Map<String, List<String>> rec = new HashMap<>();
            rec.put(AlertEngine.ROL_CONFIRMACION_MAYOR,
                    java.util.Collections.singletonList("pantalla-mayor"));
            rec.put(AlertEngine.ROL_FAMILIA_1, java.util.Collections.singletonList("familia-1"));
            rec.put(AlertEngine.ROL_FAMILIA_2, java.util.Collections.singletonList("familia-2"));
            rec.put(AlertEngine.ROL_FAMILIA_3, java.util.Collections.singletonList("familia-3"));
            // E: teleasistencia como último escalón de CRITICO si la familia
            // guardó el número (etiqueta simbólica, NUNCA el número; SIMULADO).
            boolean tele = !AbueloStore.teleasistenciaNumero(c).isEmpty();
            cfg.escalation.put(AlertEngine.CRITICO,
                    org.abueloos.os.TeleasistenciaCore.pasosCritico(tele));
            if (tele) {
                rec.put(AlertEngine.ROL_TELEASISTENCIA,
                        java.util.Collections.singletonList("teleasistencia"));
            }
            cfg.recipients = rec;
            cfgRef = cfg;
            outbox = new AlertEngine.SimulatedQueue();
            engine = new AlertEngine(cfg, outbox);
            // C3: estado persistido (alertas abiertas, escalado, cooldowns):
            // un reinicio del móvil ya no pierde un SOS en curso.
            String guardado = AbueloStore.alertEngineState(c);
            if (guardado != null && !guardado.isEmpty()) {
                engine.importState(guardado);
            }
            // A4-integridad: la cola también se restaura. Solo viaja el
            // sufijo SIN subir, así que el offset viejo (que apuntaba a la
            // cola completa de antes del reinicio) vuelve a cero. Y sin
            // cola guardada (móvil actualizado desde una versión anterior)
            // un offset viejo k dejaría los k primeros avisos nuevos sin
            // subir jamás [medido por el auditor]: siempre a cero al crear.
            String cola = AbueloStore.alertOutboxState(c);
            if (cola != null && !cola.isEmpty()) {
                importOutboxSuffix(cola);
            }
            AbueloStore.setAlertUploadOffset(c, 0);
            // Identidad del provisionamiento USB (AbueloStore.setElderProfile):
            // el tag es el elder_id de la nube y el nombre sale en los textos
            // ("Carmen"), nunca "persona sin identificar (tag movil)".
            aplicarIdentidad(c);
        }
        return engine;
    }

    /**
     * Re-aplica tag y nombre del provisionamiento al motor YA creado. La
     * llama AbueloStore.setElderProfile: si el motor nació antes del
     * provisionamiento, el siguiente aviso ya sale con el nombre (D3).
     * Aplica a TODAS las alertas del móvil (SOS incluido), no solo al escudo.
     */
    public static synchronized void aplicarIdentidad(Context c) {
        String id = AbueloStore.elderId(c);
        if (id != null && !id.isEmpty() && !id.equals(tag)) {
            // C3b: las alertas vivas (incluidas las restauradas del estado
            // guardado) pasan al tag nuevo; si no, los eventos nuevos
            // abrían duplicados que nadie cerraba.
            if (engine != null) engine.retag(tag, id);
            tag = id;
        }
        if (cfgRef != null) {
            String nombre = AbueloStore.elderName(c);
            if (nombre != null && !nombre.isEmpty()) cfgRef.personas.put(tag, nombre);
        }
    }

    /**
     * E: la familia guardó o quitó el número de teleasistencia; re-aplica la
     * cadena CRITICO y los destinatarios sobre el motor vivo (mismo patrón
     * que aplicarIdentidad). Si el motor aún no existe, al crearse ya lee
     * el número de las prefs.
     */
    public static synchronized void aplicarTeleasistencia(Context c) {
        if (cfgRef == null) return;
        boolean tele = !AbueloStore.teleasistenciaNumero(c).isEmpty();
        // Recipients ANTES que escalado (reserva de auditoría 9 dic): hay
        // llamadas al motor sin lock (SosActivity, listeners, ScamShield);
        // si el escalado nuevo apareciera antes que sus destinatarios, un
        // tick concurrente resolvería el rol teleasistencia sin recipients
        // y destinatarios() lanzaría.
        if (tele) {
            cfgRef.recipients.put(AlertEngine.ROL_TELEASISTENCIA,
                    java.util.Collections.singletonList("teleasistencia"));
        } else {
            cfgRef.recipients.remove(AlertEngine.ROL_TELEASISTENCIA);
        }
        cfgRef.escalation.put(AlertEngine.CRITICO,
                org.abueloos.os.TeleasistenciaCore.pasosCritico(tele));
    }

    public static synchronized AlertEngine.SimulatedQueue outbox(Context c) {
        engine(c);
        return outbox;
    }

    /** Identidad del evento SOS: el tag/elder configurado; nunca adivinado. */
    public static synchronized String sosTag(Context c) {
        return tag;
    }

    public static synchronized void setSosTag(String t) {
        if (t != null && !t.isEmpty()) tag = t;
    }

    /**
     * Un tick del motor + persistencia (C3). Lo llaman SosActivity (1 s con
     * la pantalla abierta) y AbueloCoreService (30 s en segundo plano: el
     * escalado a familia 1+2 avanza aunque el mayor no toque el móvil).
     * monoS es el reloj monótono (SystemClock.elapsedRealtime()/1000, C3c):
     * el escalado/TTL lo sigue a él, no a la hora de pared.
     */
    public static synchronized void tick(Context c, long nowS, long monoS) {
        engine(c).tick(nowS, monoS, bootCount(c));
        guardar(c);
    }

    /** Id de arranque del terminal (C3d); -1 si no se puede leer. */
    public static int bootCount(Context c) {
        return android.provider.Settings.Global.getInt(
                c.getContentResolver(), android.provider.Settings.Global.BOOT_COUNT, -1);
    }

    /** Persiste el estado del motor tras eventos que no van seguidos de tick. */
    public static synchronized void guardar(Context c) {
        if (engine != null) {
            AbueloStore.setAlertEngineState(c, engine.exportState());
            AbueloStore.setAlertOutboxState(c, exportOutboxSuffix(c));
        }
    }

    // ------------------------------------------------------------------
    // Persistencia de la cola (A4-integridad, auditoría 9 dic): los mensajes
    // encolados y AÚN no aceptados por la nube sobrevivían solo en memoria:
    // un reinicio del móvil los perdía para siempre. Se guarda el SUFIJO sin
    // subir (desde alertUploadOffset) en texto plano, mismo estilo que
    // AlertEngine.exportState (Java puro, URLEncoder, import tolerante: una
    // línea corrupta se ignora y nunca impide arrancar).
    // ------------------------------------------------------------------

    private static final String OUTBOX_MAGIC = "LZOUT1";

    /** Máximo de mensajes del sufijo que se persisten (A4 v2, auditor): con
     *  la nube caída el sufijo crece sin límite y se reescribía entero cada
     *  segundo con la pantalla SOS abierta. Se conservan los MÁS NUEVOS; los
     *  más antiguos se descartan solo de la persistencia (siguen en memoria
     *  y se suben si la nube vuelve antes del reinicio). */
    private static final int MAX_OUTBOX_PERSISTIDOS = 500;

    private static String enc(String v) {
        if (v == null) return "";
        try {
            return java.net.URLEncoder.encode(v, "UTF-8");
        } catch (java.io.UnsupportedEncodingException e) {
            return "";
        }
    }

    private static String dec(String v) {
        if (v == null || v.isEmpty()) return null;
        try {
            return java.net.URLDecoder.decode(v, "UTF-8");
        } catch (IllegalArgumentException | java.io.UnsupportedEncodingException e) {
            return null;
        }
    }

    /** El sufijo sin subir de la cola, serializado. "" si no hay motor. */
    static synchronized String exportOutboxSuffix(Context c) {
        if (outbox == null) return "";
        int offset = Math.max(0, AbueloStore.alertUploadOffset(c));
        java.util.List<AlertEngine.Message> msgs = outbox.messages;
        StringBuilder b = new StringBuilder(512);
        b.append(OUTBOX_MAGIC).append('\n');
        int desde = Math.max(offset, msgs.size() - MAX_OUTBOX_PERSISTIDOS);
        for (int i = desde; i < msgs.size(); i++) {
            AlertEngine.Message m = msgs.get(i);
            StringBuilder dest = new StringBuilder();
            for (String d : m.destinatarios) {
                if (dest.length() > 0) dest.append(',');
                dest.append(enc(d));
            }
            b.append("msg")
                    .append('\t').append(enc(m.alertaId))
                    .append('\t').append(enc(m.nivel))
                    .append('\t').append(enc(m.accion))
                    .append('\t').append(dest)
                    .append('\t').append(enc(m.texto))
                    .append('\t').append(m.t)
                    .append('\t').append(enc(m.certeza))
                    .append('\t').append(enc(m.prioridadCsi))
                    .append('\t').append(enc(m.fall))
                    .append('\t').append(enc(m.evidenciaOrigen))
                    .append('\n');
        }
        return b.toString();
    }

    /** Restaura el sufijo exportado por exportOutboxSuffix. Nunca lanza. */
    static synchronized void importOutboxSuffix(String state) {
        if (state == null || outbox == null) return;
        String[] lines = state.split("\n");
        if (lines.length == 0 || !OUTBOX_MAGIC.equals(lines[0])) return;
        for (int i = 1; i < lines.length; i++) {
            try {
                String[] f = lines[i].split("\t", -1);
                if (f.length < 10 || !"msg".equals(f[0])) continue;
                AlertEngine.Message m = new AlertEngine.Message();
                m.alertaId = dec(f[1]);
                m.nivel = dec(f[2]);
                m.accion = dec(f[3]);
                java.util.List<String> dest = new java.util.ArrayList<>();
                if (f[4] != null && !f[4].isEmpty()) {
                    for (String d : f[4].split(",")) dest.add(dec(d));
                }
                m.destinatarios = dest;
                // El texto puede ser "" (la cola en memoria lo acepta y el
                // export lo escribe como campo vacío): dec("") da null y lo
                // descartaba al restaurar [medido por el auditor]. El filtro
                // queda tan permisivo como el origen: solo se salta lo que
                // no es un mensaje (sin id o sin acción).
                m.texto = f[5].isEmpty() ? "" : dec(f[5]);
                m.t = Long.parseLong(f[6]);
                m.certeza = dec(f[7]);
                m.prioridadCsi = dec(f[8]);
                m.fall = dec(f[9]);
                m.evidenciaOrigen = f.length > 10 ? dec(f[10]) : null;
                if (m.alertaId == null || m.accion == null) continue;
                // C3d (auditor): un escape roto (%ZZ) da texto null; con él
                // el POST de subida falla (columna not null) y bloquearía la
                // cola entera hasta el reinicio. Se descarta ese mensaje.
                if (m.texto == null) {
                    android.util.Log.w("AlertCenter",
                            "mensaje de la cola descartado: texto con escape roto ("
                                    + m.alertaId + ")");
                    continue;
                }
                outbox.enqueue(m);
            } catch (RuntimeException ignored) {
                // Una línea corrupta no puede impedir el arranque.
            }
        }
    }

    /** Solo tests: reinicia el motor y la cola. */
    public static synchronized void resetForTests() {
        engine = null;
        cfgRef = null;
        outbox = null;
        tag = "movil";
    }
}
