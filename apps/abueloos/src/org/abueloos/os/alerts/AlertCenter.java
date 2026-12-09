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
        engine(c).tick(nowS, monoS);
        guardar(c);
    }

    /** Persiste el estado del motor tras eventos que no van seguidos de tick. */
    public static synchronized void guardar(Context c) {
        if (engine != null) {
            AbueloStore.setAlertEngineState(c, engine.exportState());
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
