package org.abueloos.os.alerts;

import android.content.Context;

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
            cfg.recipients = rec;
            outbox = new AlertEngine.SimulatedQueue();
            engine = new AlertEngine(cfg, outbox);
        }
        return engine;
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

    /** Solo tests: reinicia el motor y la cola. */
    public static synchronized void resetForTests() {
        engine = null;
        outbox = null;
        tag = "movil";
    }
}
