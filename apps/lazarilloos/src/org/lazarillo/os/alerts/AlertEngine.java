package org.lazarillo.os.alerts;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Motor de escalado de alertas a personas (mejora 5). Port a Java de la
 * semántica de alerts/policy.py del repo Lazarillo (MotorAlertas), con el
 * escalado pedido por Nico: confirmación de 30 s en la pantalla del mayor,
 * después familia 1/2/3, y emergencias (112) SOLO como último paso, nunca en
 * la configuración por defecto.
 *
 * SIMULADO / DISEÑO: sin envío real. Los mensajes se entregan a un MessageSink
 * (cola local); los destinatarios son etiquetas simbólicas configuradas de
 * forma explícita, nunca números. Nada aquí abre sockets ni contacta con nadie.
 *
 * Reglas duras heredadas:
 *  - El motor NO infiere caídas: solo registra la certeza que declaró la
 *    fuente (NOT_INFERRED/CANDIDATO/OBSERVADO).
 *  - AVISO/CRITICO nunca se enfrían ni se limitan; cooldown y rate-limit solo
 *    acotan VIGILANCIA/INFO.
 *  - El ack explícito frena el escalado de esa alerta.
 *  - TTL: si la fuente calla más de ttl_s la alerta se cierra EXPIRADA con un
 *    mensaje de dispositivo (NUNCA redactado como "la persona está bien").
 *  - Frescura: evidencia más vieja que max_evidence_age_s se rechaza.
 *  - Identidad nunca adivinada: sin alias se dice "persona sin identificar (tag X)".
 *  - CSI solo anota prioridad en el mensaje; nunca cierra ni baja un aviso.
 *  - Sin destinatarios configurados para un rol, encolar falla en voz alta.
 *  - Reloj inyectado (segundos); el motor no lee el reloj del sistema: es
 *    ensayable en el host. Dos entradas: la hora de pared (t) y un reloj
 *    MONÓTONO (mono; elapsedRealtime en el móvil). La pared solo estampa
 *    evidencia y textos; el ESCALADO y el TTL corren en "tiempo motor",
 *    derivado del monótono con un ancla persistida (C3c): un salto NTP o
 *    un ajuste manual no adelanta avisos ni caduca un SOS vivo, y un
 *    retroceso de la pared no congela el escalado. Si el monótono
 *    retrocede (reinicio del terminal) el tiempo motor continúa desde lo
 *    persistido: el tiempo apagado no cuenta (lado seguro: retrasa,
 *    nunca adelanta). Las sobrecargas sin mono usan mono=t, es decir, el
 *    comportamiento de C3b (clamp de pared). Deriva menor y segura: con
 *    mono=t los retrocesos de pared de 1 s acumulan como mucho segundos
 *    de retraso; con mono real ninguno (el monótono no retrocede).
 */
public final class AlertEngine {

    public static final String INFO = "INFO";
    public static final String VIGILANCIA = "VIGILANCIA";
    public static final String AVISO = "AVISO";
    public static final String CRITICO = "CRITICO";
    private static final List<String> ORDEN = Arrays.asList(INFO, VIGILANCIA, AVISO, CRITICO);

    /** Contrato de textos (Indoor-UWB/alerts/textos.py): todo mensaje a personas
     *  lleva la marca y la etiqueta de evidencia mientras el canal sea simulado. */
    public static final String MARCA = "[Lazarillo SIMULADO]";
    public static final String ETIQUETA = "SIMULADO; sin validación clínica; NO PROBADO en hardware";

    /** Subcadenas (minúsculas, sin tildes) que NUNCA pueden llegar a una persona
     *  (claims clínicos o de producto sanitario), de textos.py PROHIBIDAS. */
    private static final String[] PROHIBIDAS = {
            "diagnostico", "diagnosis", "emergencia medica", "ha sufrido",
            "ha tenido un", "infarto", "ictus", "parada cardiaca",
            "monitorizacion medica", "dispositivo medico", "salva vidas",
            "salvavidas", "certificad", "ambulancia en camino",
            "caida confirmada", "se ha caido", "deteccion de caidas fiable",
            "fiabilidad medica", "paciente"};

    /** Etiqueta simbólica estricta (cola.py): slug; rechaza teléfonos, emails y URLs. */
    private static boolean esSimbolico(String rid) {
        return rid != null && rid.matches("^[a-z][a-z0-9-]{0,63}$");
    }

    /** Guarda anti claims clínicos (textos.py validar_texto). Falla en voz alta. */
    public static String validarTexto(String texto) {
        if (texto == null || texto.trim().isEmpty())
            throw new IllegalStateException("texto vacío o no textual");
        if (!texto.contains(MARCA))
            throw new IllegalStateException("falta la marca SIMULADO en el texto");
        if (!texto.contains(ETIQUETA))
            throw new IllegalStateException("falta la etiqueta de evidencia en el texto");
        String low = java.text.Normalizer.normalize(texto, java.text.Normalizer.Form.NFD)
                .replaceAll("\\p{M}", "").toLowerCase(java.util.Locale.ROOT);
        for (String p : PROHIBIDAS) {
            if (low.contains(p))
                throw new IllegalStateException("lenguaje prohibido '" + p + "' en el texto");
        }
        return texto;
    }

    public static final String ABIERTA = "ABIERTA";
    public static final String RESUELTA = "RESUELTA";
    public static final String EXPIRADA = "EXPIRADA";
    public static final String DESCARTADA = "DESCARTADA";

    /** Roles simbólicos de destinatario. 'emergencias_112' existe pero NINGÚN
     *  escalado por defecto lo usa: activarlo exige configuración explícita. */
    public static final String ROL_CONFIRMACION_MAYOR = "confirmacion_mayor";
    public static final String ROL_FAMILIA_1 = "cuidador_principal";
    public static final String ROL_FAMILIA_2 = "contacto_secundario";
    public static final String ROL_FAMILIA_3 = "contacto_terciario";
    public static final String ROL_112 = "emergencias_112";
    /** Centro de teleasistencia (E, 9 dic): NINGÚN escalado por defecto lo
     *  usa; AlertCenter lo cablea como último paso de CRITICO solo si la
     *  familia guardó el número en el panel. */
    public static final String ROL_TELEASISTENCIA = "teleasistencia";

    /** Un paso de escalado: tras_s segundos sin acuse, avisar a estos roles;
     *  repite_cada_s opcional repite el último paso. */
    public static final class Step {
        public final long trasS;
        public final List<String> roles;
        public final Long repiteCadaS;
        public Step(long trasS, List<String> roles) { this(trasS, roles, null); }
        public Step(long trasS, List<String> roles, Long repiteCadaS) {
            if (trasS <= 0) throw new IllegalArgumentException("tras_s debe ser positivo");
            if (roles == null || roles.isEmpty()) throw new IllegalArgumentException("paso sin roles");
            if (repiteCadaS != null && repiteCadaS <= 0)
                throw new IllegalArgumentException("repite_cada_s debe ser positivo");
            this.trasS = trasS;
            this.roles = Collections.unmodifiableList(new ArrayList<>(roles));
            this.repiteCadaS = repiteCadaS;
        }
    }

    /** Configuración. Los valores por defecto son SUPUESTO (hipótesis de
     *  partida, a calibrar; sin validación clínica ni en hardware) y NUNCA
     *  incluyen emergencias_112. */
    public static final class Config {
        /** rol -> etiquetas simbólicas; OBLIGATORIO para encolar. */
        public Map<String, List<String>> recipients = new HashMap<>();
        /** tag -> alias opcional; NUNCA se adivina identidad. */
        public Map<String, String> personas = new HashMap<>();
        /** id de zona -> nombre legible opcional. */
        public Map<String, String> zoneNames = new HashMap<>();
        public long maxEvidenceAgeS = 30;
        public long ttlS = 3600;
        public long cooldownWatchS = 1800;   // solo VIGILANCIA/INFO tras resolverse
        public int rateLimitPorClave = 3;
        public long rateLimitVentanaClaveS = 3600;
        public int rateLimitGlobal = 20;
        public long rateLimitVentanaGlobalS = 3600;
        /** Escudo anti-estafa: avisos PUNTUALES (sin alerta abierta), como
         *  máximo 1 por tipo y persona en esta ventana (SUPUESTO, a calibrar).
         *  El primer bloqueo de cada tipo avisa en el momento; las
         *  repeticiones dentro de la ventana se CUENTAN y el siguiente aviso
         *  que salga lleva el recuento ("y N más desde el último aviso"). */
        public long escudoCooldownS = 4 * 3600;
        public Map<String, List<Step>> escalation = defaultEscalation();

        // ---- Perfil SIMULTANEO 112 (decisión de Nico, 8-dic-2026) ----
        // Ante certeza de caída declarada por la fuente, o NECESITO AYUDA
        // confirmado, avisar a familia 1/2/3 y emergencias_112 EN EL MISMO
        // mensaje. DESACTIVADO por defecto; activarlo exige consentimiento
        // registrado, dirección guardada y destinatarios para ROL_112.
        // El 112 sigue siendo SIMULADO (etiqueta simbólica, sin llamada real);
        // la verificación legal de avisar al 112 está pendiente (otro agente).
        public boolean simultaneo112 = false;
        public boolean simultaneo112Consentimiento = false;
        public String simultaneo112Direccion = "";
        /** Caso 1 (caída): pre-alarma en pantalla sin cancelar. */
        public long simultaneo112PrealarmaS = 25;
        /** Caso 1 (caída): inmovilidad declarada por la fuente, en segundos. */
        public long simultaneo112InmovilidadS = 60;
        /** Caso 2 (botón): NECESITO AYUDA confirmado (sin cancelar en esta ventana). */
        public long simultaneo112ConfirmacionBotonS = 10;
        /** Repetición del aviso conjunto mientras nadie dé acuse. */
        public long simultaneo112RepiteS = 600;

        // ---- Reglas de bienestar de baño (solo familia, NUNCA 112) ----
        // Se alimentan de eventos de zona declarados por la fuente
        // (band zone_enter/zone_exit con zone="bano"); el motor solo cuenta
        // tiempos sobre lo declarado. 0 = regla desactivada.
        /** Sin uso del baño en X horas (aviso de bienestar, AVISO bajo). */
        public long banoSinUsoH = 24;
        /** Permanencia larga en el baño, en minutos (aviso de bienestar). */
        public long banoPermanenciaMin = 45;

        /** Confirmación 30 s → familia 1+2 (AVISO); familia 1 → 1+2+3 con
         *  repetición (CRITICO). 112 solo si alguien lo configura a mano. */
        public static Map<String, List<Step>> defaultEscalation() {
            Map<String, List<Step>> m = new HashMap<>();
            m.put(INFO, new ArrayList<>());
            m.put(VIGILANCIA, new ArrayList<>());
            m.put(AVISO, new ArrayList<>(Arrays.asList(
                    new Step(30, Collections.singletonList(ROL_CONFIRMACION_MAYOR)),
                    new Step(930, Arrays.asList(ROL_FAMILIA_1, ROL_FAMILIA_2)))));
            m.put(CRITICO, new ArrayList<>(Arrays.asList(
                    new Step(120, Collections.singletonList(ROL_FAMILIA_1)),
                    new Step(300, Arrays.asList(ROL_FAMILIA_1, ROL_FAMILIA_2, ROL_FAMILIA_3), 600L))));
            return m;
        }
    }

    /** Evento de entrada ya mapeado por la fuente (banda, botón AYUDA). */
    public static final class Event {
        /** M5: el mayor ya pulsó NECESITO AYUDA a propósito en su pantalla:
         *  el paso de confirmación en pantalla (30 s) se salta. */
        public boolean confirmadoPorMayor;
        public String source;      // 'sos' | 'band'
        public String type;        // ver mapeo en map()
        public String tag;         // identidad; NUNCA nulo en eventos que abren
        public long evidenceT;     // segundos; no futuro, no más viejo que max_evidence_age_s
        public String certainty;   // NOT_INFERRED | CANDIDATO | OBSERVADO
        public String zone;        // opcional
        public Long stillS;        // opcional
        public Boolean csi;        // opcional; SOLO anota prioridad
        public String label;       // evidencia de origen opcional
        /** Solo fuente "medicina": regla por toma ("medicina:<id>|<fecha>|<hora>"),
         *  para que cada toma dedupee y se cierre por separado. El resto de
         *  fuentes ignora este campo: su regla la fija map(). */
        public String regla;
    }

    /** Mensaje para personas, entregado al sink. */
    public static final class Message {
        public String alertaId;
        public String nivel;
        public String accion;      // abrir | subir | escalar | silenciada | resolver | descartar | expirar
        public List<String> destinatarios;
        public String texto;
        public long t;
        public String certeza;
        public String prioridadCsi; // POR_VERIFICAR | CONFIRMADA_PRESENCIA | SIN_CSI
        public String fall;
        public String evidenciaOrigen;
    }

    public interface MessageSink {
        void enqueue(Message msg);
    }

    /** Cola local simulada: guarda los mensajes en memoria (tests y demo). */
    public static final class SimulatedQueue implements MessageSink {
        public final List<Message> messages = new ArrayList<>();
        @Override public void enqueue(Message msg) { messages.add(msg); }
    }

    /** Alerta abierta o cerrada (estado interno legible para tests/UI). */
    public static final class Alert {
        public String id;
        public String tag;
        public String regla;
        public String nivel;
        public String certeza;
        public String fall;
        public String estado = ABIERTA;
        public long openedT;
        public long evidenceT;
        public String ackQuien;
        public Long ackT;
        public int msgs;
        public String zone;
        public Long stillS;
        public Boolean csi;
        public String label;
        public Long pendiente;      // fin de cooldown diferido
        public String notaExtra;    // p. ej. recuento de avisos puntuales silenciados
        public Long criticoT;       // cuándo subió a CRITICO (pre-alarma del perfil simultáneo)
        public boolean simultaneoActivo;  // el aviso conjunto familia+112 ya salió
        public int escPaso;
        public Long proxEscT;
        // C3c: marcas en tiempo motor (base monótona) para escalado/TTL;
        // openedT/evidenceT/criticoT siguen en hora de pared (textos).
        public Long aperturaMotor;
        public Long ultimoMotor;
        public Long criticoMotor;
        String key() { return tag + "|" + regla; }
    }

    public final Map<String, Integer> contadores = new HashMap<>();
    private final Config cfg;
    private final MessageSink sink;
    private final Map<String, Alert> abiertas = new LinkedHashMap<>();
    public final List<Alert> historial = new ArrayList<>();
    private final Map<String, Long> cooldownHasta = new HashMap<>();
    // Avisos puntuales (escudo anti-estafa): último envío por tag|regla y
    // repeticiones silenciadas desde entonces (van en el siguiente aviso).
    private final Map<String, Long> puntualUltimo = new HashMap<>();
    private final Map<String, Integer> puntualSuprimidos = new HashMap<>();
    // Reglas de bienestar de baño: primera vez visto, último uso y entrada actual.
    private final Map<String, Long> vistoT = new HashMap<>();
    private final Map<String, Long> ultimoBanoT = new HashMap<>();
    private final Map<String, Long> banoDentroT = new HashMap<>();
    private final Map<String, ArrayDeque<Long>> enviosClave = new HashMap<>();
    private final ArrayDeque<Long> enviosGlobal = new ArrayDeque<>();
    private int n;
    private Long reloj;
    // C3c: ancla del tiempo motor (persistida). motor = motorAncla +
    // (mono - monoAncla), monótono creciente; la hora de pared no lo mueve.
    private Long monoAncla;
    private Long motorAncla;
    private Long motor;
    // C3d: id de arranque (Settings.Global.BOOT_COUNT) persistido. Sin él,
    // un reinicio con uptime MAYOR que el de la ancla guardada (dos
    // reinicios seguidos, arranque tardío del servicio) parecía el mismo
    // arranque y un SOS vivo podía caducar [medido por el auditor].
    private Long boot;

    public AlertEngine(Config cfg, MessageSink sink) {
        if (cfg == null) throw new IllegalArgumentException("config ausente");
        validate(cfg);
        this.cfg = cfg;
        this.sink = sink != null ? sink : new SimulatedQueue();
        for (String k : Arrays.asList("dedupe", "cooldown", "rate_limit", "stale", "rechazados")) {
            contadores.put(k, 0);
        }
    }

    private static void validate(Config cfg) {
        if (cfg.maxEvidenceAgeS <= 0 || cfg.ttlS <= 0)
            throw new IllegalArgumentException("max_evidence_age_s y ttl_s deben ser positivos");
        if (cfg.cooldownWatchS < 0)
            throw new IllegalArgumentException("cooldown_watch_s debe ser >= 0");
        if (cfg.rateLimitPorClave <= 0 || cfg.rateLimitGlobal <= 0
                || cfg.rateLimitVentanaClaveS <= 0 || cfg.rateLimitVentanaGlobalS <= 0)
            throw new IllegalArgumentException("rate_limit debe ser positivo");
        for (Map.Entry<String, List<String>> e : cfg.recipients.entrySet()) {
            if (e.getValue() == null || e.getValue().isEmpty())
                throw new IllegalArgumentException("rol sin etiquetas: " + e.getKey());
            for (String d : e.getValue()) {
                if (!esSimbolico(d))
                    throw new IllegalArgumentException("destinatario no simbólico en "
                            + e.getKey() + ": " + d);
            }
        }
        if (cfg.banoSinUsoH < 0 || cfg.banoPermanenciaMin < 0)
            throw new IllegalArgumentException("umbrales de baño deben ser >= 0 (0 = desactivado)");
        if (cfg.simultaneo112) {
            if (!cfg.simultaneo112Consentimiento)
                throw new IllegalArgumentException(
                        "perfil simultáneo 112 sin consentimiento registrado");
            if (cfg.simultaneo112Direccion == null || cfg.simultaneo112Direccion.trim().isEmpty())
                throw new IllegalArgumentException(
                        "perfil simultáneo 112 sin dirección guardada");
            if (cfg.simultaneo112PrealarmaS <= 0 || cfg.simultaneo112InmovilidadS <= 0
                    || cfg.simultaneo112ConfirmacionBotonS <= 0 || cfg.simultaneo112RepiteS <= 0)
                throw new IllegalArgumentException("umbrales del perfil simultáneo 112 deben ser positivos");
            if (!cfg.recipients.containsKey(ROL_112))
                throw new IllegalArgumentException(
                        "perfil simultáneo 112 sin destinatarios para " + ROL_112);
        }
        for (Map.Entry<String, List<Step>> e : cfg.escalation.entrySet()) {
            if (!ORDEN.contains(e.getKey()))
                throw new IllegalArgumentException("nivel de escalado desconocido: " + e.getKey());
            for (Step s : e.getValue()) {
                for (String rol : s.roles) {
                    if (!cfg.recipients.isEmpty() && !cfg.recipients.containsKey(rol))
                        throw new IllegalArgumentException("escalado usa rol sin destinatarios: " + rol);
                }
            }
        }
    }

    /**
     * Actualiza solo la hora de pared (acuses desde la nube). Es un instante
     * real, no monotono: no puede mover el tiempo motor ni disparar TTL,
     * escalado o reglas de bienestar.
     */
    private void relojPared(long t) {
        if (t < 0) throw new IllegalArgumentException("t debe ser >= 0");
        if (reloj != null && t < reloj) t = reloj;
        reloj = t;
    }

    private void reloj(long t) {
        reloj(t, t);
    }

    private void reloj(long t, long mono) {
        reloj(t, mono, -1);
    }

    private void reloj(long t, long mono, long bootActual) {
        if (t < 0) throw new IllegalArgumentException("t debe ser >= 0");
        if (mono < 0) throw new IllegalArgumentException("mono debe ser >= 0");
        // C3b (auditor): tras un reinicio el reloj de pared puede ir por
        // DETRÁS del estado persistido (ajuste NTP, hora manual). Antes esto
        // lanzaba en cada tick/procesar y el catch del servicio se tragaba la
        // excepción: motor muerto en silencio. Ahora se clampa: la pared no
        // retrocede; se queda quieta hasta que la hora le alcanza.
        if (reloj != null && t < reloj) t = reloj;
        reloj = t;
        // C3c (auditor): escalado y TTL en base monótona. El móvil puede
        // arrancar con la hora atrás y NTP corregirla de golpe: con la
        // pared como base eso disparaba el escalado de un SOS vivo a los
        // pocos segundos. El tiempo motor solo sigue al monótono.
        boolean reinicio = false;
        if (monoAncla == null) {
            monoAncla = mono;
            if (motor == null) {
                motorAncla = reloj;
                motor = reloj;
            } else {
                // Estado de una versión anterior (sin ancla persistida):
                // el tiempo motor arranca del último valor guardado, no de
                // la pared de ahora (que puede haber saltado con NTP).
                motorAncla = motor;
            }
        } else if (bootActual >= 0 && boot != null && bootActual != boot) {
            // C3d: el id de arranque cambió. Sin esta comprobación, un
            // reinicio cuyo uptime YA supera al de la ancla guardada (dos
            // reinicios seguidos, servicio que arranca tarde) parecía el
            // mismo arranque y el tiempo motor saltaba: un SOS vivo podía
            // caducar o escalar de golpe [medido por el auditor].
            reinicio = true;
        } else if (mono < monoAncla) {
            // El monótono retrocedió: reinicio del terminal (elapsedRealtime
            // vuelve a 0). Respaldo para cuando no hay BOOT_COUNT (-1).
            reinicio = true;
        }
        if (reinicio) {
            // El tiempo motor continúa desde el último valor: el tiempo
            // apagado no cuenta (lado seguro: retrasa, nunca adelanta).
            monoAncla = mono;
            motorAncla = motor;
        } else {
            long cand = motorAncla + (mono - monoAncla);
            if (cand > motor) motor = cand;  // el motor nunca retrocede
        }
        if (bootActual >= 0) boot = bootActual;
    }

    /**
     * C3b (auditor): re-etiqueta el estado vivo tras un cambio de identidad
     * (p. ej. el provisionamiento USB llega después de un aviso, o el motor
     * restauró un estado guardado con el tag antiguo). Sin esto, las alertas
     * restauradas conservaban el tag viejo y los eventos nuevos abrían
     * duplicados que nadie cerraba. Si ya existe una alerta con la clave
     * destino, se conserva la más antigua y la otra se descarta.
     */
    public void retag(String viejo, String nuevo) {
        if (viejo == null || nuevo == null || viejo.equals(nuevo)) return;
        List<Alert> mover = new ArrayList<>();
        for (Alert a : abiertas.values()) {
            if (viejo.equals(a.tag)) mover.add(a);
        }
        for (Alert a : mover) {
            abiertas.remove(a.key());
            a.tag = nuevo;
            Alert choque = abiertas.get(a.key());
            if (choque != null) {
                // Duplicado: se queda la más antigua; la otra, al historial.
                Alert viva = choque.openedT <= a.openedT ? choque : a;
                Alert descartada = viva == choque ? a : choque;
                abiertas.put(viva.key(), viva);
                descartada.estado = DESCARTADA;
                historial.add(descartada);
            } else {
                abiertas.put(a.key(), a);
            }
        }
        // Claves "tag|regla" (cooldowns, ventanas puntuales, rate limit) y
        // claves "tag" a secas (relojes de zona/bienestar).
        rekeyLong(cooldownHasta, viejo, nuevo);
        rekeyLong(puntualUltimo, viejo, nuevo);
        rekeyInt(puntualSuprimidos, viejo, nuevo);
        rekeyLong(vistoT, viejo, nuevo);
        rekeyLong(ultimoBanoT, viejo, nuevo);
        rekeyLong(banoDentroT, viejo, nuevo);
        rekeyDeque(enviosClave, viejo, nuevo);
    }

    private static String retagKey(String k, String viejo, String nuevo) {
        if (viejo.equals(k)) return nuevo;
        if (k.startsWith(viejo + "|")) return nuevo + k.substring(viejo.length());
        return null;
    }

    private static void rekeyLong(Map<String, Long> m, String viejo, String nuevo) {
        List<String> claves = new ArrayList<>();
        for (String k : m.keySet()) {
            if (retagKey(k, viejo, nuevo) != null) claves.add(k);
        }
        for (String k : claves) {
            Long v = m.remove(k);
            String nk = retagKey(k, viejo, nuevo);
            if (v != null && nk != null && !m.containsKey(nk)) m.put(nk, v);
        }
    }

    private static void rekeyInt(Map<String, Integer> m, String viejo, String nuevo) {
        List<String> claves = new ArrayList<>();
        for (String k : m.keySet()) {
            if (retagKey(k, viejo, nuevo) != null) claves.add(k);
        }
        for (String k : claves) {
            Integer v = m.remove(k);
            String nk = retagKey(k, viejo, nuevo);
            if (v != null && nk != null && !m.containsKey(nk)) m.put(nk, v);
        }
    }

    private static void rekeyDeque(Map<String, ArrayDeque<Long>> m, String viejo, String nuevo) {
        List<String> claves = new ArrayList<>();
        for (String k : m.keySet()) {
            if (retagKey(k, viejo, nuevo) != null) claves.add(k);
        }
        for (String k : claves) {
            ArrayDeque<Long> v = m.remove(k);
            String nk = retagKey(k, viejo, nuevo);
            if (v != null && nk != null && !m.containsKey(nk)) m.put(nk, v);
        }
    }

    public List<Alert> abiertas() {
        return new ArrayList<>(abiertas.values());
    }

    // ---------------------------------------------------------------- mapeo

    /** Mapea el evento de origen a (accion, regla, nivel, certeza). Falla en voz alta. */
    private static String[] map(Event ev) {
        if ("sos".equals(ev.source)) {
            if ("pulsado".equals(ev.type)) return new String[]{"abrir", "sos", AVISO, "OBSERVADO"};
            if ("cancelado".equals(ev.type)) return new String[]{"cerrar_resuelta", "sos", null, null};
        } else if ("band".equals(ev.source)) {
            if ("fall_candidate".equals(ev.type)) return new String[]{"abrir", "caida", VIGILANCIA, "CANDIDATO"};
            if ("fall_confirmed".equals(ev.type)) return new String[]{"abrir", "caida", CRITICO, "OBSERVADO"};
            if ("fall_normal".equals(ev.type)) return new String[]{"cerrar_baseline", "caida", null, null};
            if ("button".equals(ev.type)) return new String[]{"abrir", "boton", AVISO, "OBSERVADO"};
            if ("offline".equals(ev.type)) return new String[]{"abrir", "datos", INFO, "OBSERVADO"};
            if ("online".equals(ev.type)) return new String[]{"cerrar_datos_ok", "datos", null, null};
            if ("sin_inmovilidad".equals(ev.type)) return new String[]{"cerrar_resuelta", "inmovilidad", null, null};
            if ("inmovilidad".equals(ev.type)) return new String[]{"abrir", "inmovilidad", VIGILANCIA, "OBSERVADO"};
            throw new IllegalArgumentException("tipo band desconocido: " + ev.type);
        } else if ("movil".equals(ev.source)) {
            // Acelerómetro del propio móvil (D, 9 dic): el FallDetectorCore
            // DECLARA candidatos; el motor no infiere nada (regla dura).
            // Misma regla "caida" que la pulsera: la clave tag|regla dedupea
            // (si la pulsera ya abrió la caída, el móvil no duplica el aviso).
            if ("fall_candidate".equals(ev.type)) return new String[]{"abrir", "caida", VIGILANCIA, "CANDIDATO"};
            if ("fall_normal".equals(ev.type)) return new String[]{"cerrar_baseline", "caida", null, null};
            // B: fence del móvil (FenceCore DECLARA entradas/salidas; el motor
            // no infiere nada). Interino sin flag 'alarma' por zona (eso es la
            // 011 de Nico): toda salida de zona avisa a la familia por la vía
            // de siempre (AVISO, sin rate-limit, etiquetas simbólicas).
            if ("fence_exit".equals(ev.type)) return new String[]{"abrir", "fence", AVISO, "OBSERVADO"};
            if ("fence_enter".equals(ev.type)) return new String[]{"resolver", "fence", null, null};
            throw new IllegalArgumentException("tipo movil desconocido: " + ev.type);
        } else if ("medicina".equals(ev.source)) {
            // Toma sin confirmar (MedEscalationRunner, tras flag de familia):
            // el móvil DECLARA que pasó la ventana sin confirmación; el motor
            // no infiere que no se la tomó. AVISO: la familia recibe el aviso
            // por la vía de siempre (cola → elder_alert_messages → sondeo de
            // Familia + webhook si está configurado) y el escalado AVISO de
            // siempre reavisa si nadie acusa. Nunca CRITICO ni 112 por una
            // medicina sin confirmar.
            String regla = ev.regla != null && ev.regla.startsWith("medicina:")
                    ? ev.regla : "medicina";
            if ("sin_confirmar".equals(ev.type))
                return new String[]{"abrir", regla, AVISO, "OBSERVADO"};
            if ("confirmada".equals(ev.type))
                return new String[]{"cerrar_resuelta", regla, null, null};
            if ("caducada".equals(ev.type))
                return new String[]{"cerrar_expirada", regla, null, null};
            throw new IllegalArgumentException("tipo medicina desconocido: " + ev.type);
        } else if ("escudo".equals(ev.source)) {
            // Escudo anti-estafa del propio móvil (ScamShieldCore): certeza
            // NOT_INFERRED porque el móvil no infiere estafas; informa de
            // que su escudo actuó. VIGILANCIA: aviso a familia-1, sin
            // escalado y con freno anti-tormenta.
            if ("sms_bloqueado".equals(ev.type)) return new String[]{"puntual", "escudo_smishing", VIGILANCIA, "NOT_INFERRED"};
            if ("llamada_rechazada".equals(ev.type)) return new String[]{"puntual", "escudo_llamada", VIGILANCIA, "NOT_INFERRED"};
            if ("app_en_llamada".equals(ev.type)) return new String[]{"puntual", "escudo_app", VIGILANCIA, "NOT_INFERRED"};
            throw new IllegalArgumentException("tipo escudo desconocido: " + ev.type);
        } else {
            throw new IllegalArgumentException("source desconocida: " + ev.source);
        }
        throw new IllegalArgumentException("tipo " + ev.source + " desconocido: " + ev.type);
    }

    // ---------------------------------------------------------------- entrada

    /**
     * Traga un evento de origen; devuelve los mensajes encolados.
     *
     * @deprecated solo tests: equivale a mono=t (comportamiento C3b). El
     * móvil debe llamar a {@link #procesar(Event, long, long, long)}.
     */
    @Deprecated
    public List<Message> procesar(Event ev, long t) {
        return procesar(ev, t, t);
    }

    /** Variante con reloj monótono inyectado (C3c): escalado/TTL en base mono. */
    public List<Message> procesar(Event ev, long t, long mono) {
        return procesar(ev, t, mono, -1);
    }

    /** Variante completa (C3d): boot es Settings.Global.BOOT_COUNT o -1. */
    public List<Message> procesar(Event ev, long t, long mono, long boot) {
        reloj(t, mono, boot);
        if (ev == null) throw new IllegalArgumentException("evento nulo");
        if (ev.tag == null || ev.tag.isEmpty()) {
            contadores.put("rechazados", contadores.get("rechazados") + 1);
            throw new IllegalArgumentException("evento sin tag: identidad nunca se adivina");
        }
        if (ev.evidenceT > t || t - ev.evidenceT > cfg.maxEvidenceAgeS) {
            // evidencia vieja o del futuro: se rechaza, NUNCA se avisa con ella
            contadores.put("stale", contadores.get("stale") + 1);
            return Collections.emptyList();
        }
        vistoT.putIfAbsent(ev.tag, motor);
        // Eventos de zona declarados por la fuente (p. ej. band): alimentan las
        // reglas de bienestar de baño; nunca abren aviso por sí mismos.
        if ("band".equals(ev.source)
                && ("zone_enter".equals(ev.type) || "zone_exit".equals(ev.type))) {
            return eventoZona(ev, t);
        }
        String[] m = map(ev);
        String accion = m[0], regla = m[1], nivel = m[2], certeza = m[3];
        String key = ev.tag + "|" + regla;

        // Aviso PUNTUAL (escudo anti-estafa): no abre alerta (no dedupea para
        // siempre ni queda pendiente de tick()); emite como máximo 1 por tipo
        // y persona dentro de cfg.escudoCooldownS. Cada bloqueo del escudo es
        // una señal que la familia debe poder ver repetirse.
        if ("puntual".equals(accion)) {
            Long ult = puntualUltimo.get(key);
            if (ult != null && motor - ult < cfg.escudoCooldownS) {
                // Silenciado por ventana: se CUENTA y va en el siguiente aviso.
                puntualSuprimidos.merge(key, 1, Integer::sum);
                contadores.put("cooldown", contadores.get("cooldown") + 1);
                return Collections.emptyList();
            }
            Alert a = new Alert();
            a.id = String.format("P-%04d", ++n);
            a.tag = ev.tag;
            a.regla = regla;
            a.nivel = nivel;
            a.certeza = certeza;
            a.fall = certeza == null ? "NOT_INFERRED" : certeza;
            a.openedT = t;
            a.evidenceT = ev.evidenceT;
            a.label = ev.label;
            int extras = puntualSuprimidos.containsKey(key) ? puntualSuprimidos.get(key) : 0;
            if (extras > 0) a.notaExtra = "Desde el último aviso de este tipo hubo " + extras + " más.";
            Message msg = enviar(a, "abrir", t, null, null, false, null);
            if (msg == null) {
                // Rate limit del motor: el aviso NO salió; no consumir la
                // ventana ni el recuento (D1a: el siguiente lo intenta de
                // nuevo con todo acumulado).
                return Collections.emptyList();
            }
            puntualUltimo.put(key, motor);
            puntualSuprimidos.remove(key);
            return Collections.singletonList(msg);
        }
        String fall = certeza == null ? "NOT_INFERRED" : certeza;
        List<Message> salida = new ArrayList<>();

        if ("abrir".equals(accion)) {
            Alert a = abiertas.get(key);
            if (a != null) {
                a.evidenceT = ev.evidenceT;
                a.ultimoMotor = motor;
                if (ev.zone != null) a.zone = ev.zone;
                if (ev.stillS != null) a.stillS = ev.stillS;
                if (ev.csi != null) a.csi = ev.csi;
                if (ORDEN.indexOf(nivel) > ORDEN.indexOf(a.nivel)) {
                    // subida de nivel: misma alerta, nuevo mensaje, escalado del nivel nuevo
                    a.nivel = nivel;
                    if (CRITICO.equals(nivel)) { a.criticoT = t; a.criticoMotor = motor; }
                    a.certeza = certeza;
                    a.fall = fall;
                    a.pendiente = null;
                    programarEscalado(a, t);
                    Message msg = enviar(a, "subir", t, null, null, sinFreno(nivel), null);
                    if (msg != null) salida.add(msg);
                } else {
                    contadores.put("dedupe", contadores.get("dedupe") + 1);
                }
                return salida;
            }
            a = new Alert();
            a.id = String.format("A-%04d", ++n);
            a.tag = ev.tag;
            a.regla = regla;
            a.nivel = nivel;
            a.certeza = certeza;
            a.fall = fall;
            a.openedT = t;
            a.evidenceT = ev.evidenceT;
            a.aperturaMotor = motor;
            a.ultimoMotor = motor;
            a.zone = ev.zone;
            a.stillS = ev.stillS;
            a.csi = ev.csi;
            a.label = ev.label;
            if (CRITICO.equals(nivel)) { a.criticoT = t; a.criticoMotor = motor; }
            abiertas.put(key, a);
            programarEscalado(a, t);
            // M5: si el mayor ya pulsó NECESITO AYUDA a propósito, el primer
            // paso (confirmación en su pantalla a los 30 s) no tiene sentido:
            // se salta y la familia llega en su tiempo normal (+930 s).
            if ("sos".equals(regla) && ev.confirmadoPorMayor) {
                List<Step> pasos = cfg.escalation.get(a.nivel);
                if (pasos != null && pasos.size() > 1) {
                    a.escPaso = 1;
                    a.proxEscT = motor + pasos.get(1).trasS;
                }
            }
            Long frio = cooldownHasta.get(key);
            if (!sinFreno(nivel) && frio != null && motor < frio) {
                // cooldown: el aviso EXISTE y se ve en abiertas(), pero el mensaje
                // se difiere al fin del cooldown (anti tormenta)
                contadores.put("cooldown", contadores.get("cooldown") + 1);
                a.pendiente = frio;
            } else {
                Message msg = enviar(a, "abrir", t, null, null, sinFreno(nivel), null);
                if (msg != null) salida.add(msg);
            }
            return salida;
        }

        // cierres
        Alert a = abiertas.get(key);
        if (a == null) {
            contadores.put("dedupe", contadores.get("dedupe") + 1);
            return salida;
        }
        a.evidenceT = ev.evidenceT;
        if ("cerrar_baseline".equals(accion) && "CANDIDATO".equals(a.certeza)) {
            if (a.msgs > 0) {
                Message msg = enviar(a, "descartar", t, null, INFO, true, null);
                if (msg != null) salida.add(msg);
            }
            cerrar(a, DESCARTADA);
        } else if ("cerrar_expirada".equals(accion)) {
            // Medicina sin confirmar pasadas 6 h: se cierra por antigüedad,
            // nunca como si se la hubiera tomado (mismo criterio que el TTL).
            if (a.msgs > 0 && a.pendiente == null) {
                Message msg = enviar(a, "expirar", t, null, INFO, true, null);
                if (msg != null) salida.add(msg);
            }
            cerrar(a, EXPIRADA);
        } else {
            if (a.msgs > 0 && a.pendiente == null) {
                Message msg = enviar(a, "cerrar_datos_ok".equals(accion) ? "abrir" : "resolver",
                        t, null, INFO, true, "cerrar_datos_ok".equals(accion) ? "datos_ok" : null);
                if (msg != null) salida.add(msg);
            }
            cerrar(a, RESUELTA);
        }
        return salida;
    }

    /** Acuse de recibo explícito; frena el escalado de esa alerta. */
    public boolean ack(String alertaId, long t, String quien) {
        relojPared(t);
        if (quien == null || quien.isEmpty())
            throw new IllegalArgumentException("quien ack vacío");
        for (Alert a : abiertas.values()) {
            if (a.id.equals(alertaId)) {
                a.ackQuien = quien;
                a.ackT = t;
                a.proxEscT = null;
                return true;
            }
        }
        return false;
    }

    /**
     * Cierra desde la familia una alerta abierta (acuse + resuelta). No emite
     * mensaje nuevo: el acuse ya viene de la nube y volver a encolarlo crearía
     * un bucle de subida. La usa FamilySyncClient al leer resolved_at de
     * elder_alert_messages. Idempotente: si no está abierta devuelve false.
     */
    public boolean resolver(String alertaId, long t, String quien) {
        relojPared(t);
        for (Alert a : new ArrayList<>(abiertas.values())) {
            if (a.id.equals(alertaId)) {
                if (quien != null && !quien.isEmpty()) {
                    a.ackQuien = quien;
                    a.ackT = t;
                }
                a.proxEscT = null;
                cerrar(a, RESUELTA);
                return true;
            }
        }
        return false;
    }

    /**
     * @deprecated solo tests: equivale a mono=t (comportamiento C3b). El
     * móvil debe llamar a {@link #tick(long, long, long)}.
     */
    @Deprecated
    public List<Message> tick(long t) {
        return tick(t, t);
    }

    /** Avanza el reloj: escalados sin acuse, mensajes diferidos y TTL.
     *  mono es el reloj monótono inyectado (C3c): los plazos lo siguen a él. */
    public List<Message> tick(long t, long mono) {
        return tick(t, mono, -1);
    }

    /** Variante completa (C3d): boot es Settings.Global.BOOT_COUNT o -1. */
    public List<Message> tick(long t, long mono, long boot) {
        reloj(t, mono, boot);
        List<Message> salida = new ArrayList<>();
        for (Alert a : new ArrayList<>(abiertas.values())) {
            if (a.pendiente != null && motor >= a.pendiente) {
                a.pendiente = null;
                Message msg = enviar(a, "silenciada", t, null, null, false, null);
                if (msg != null) salida.add(msg);
            }
            if (!ABIERTA.equals(a.estado)) continue;
            // Estado restaurado de una versión anterior: sin marcas motor,
            // el plazo reinicia desde ya (lado seguro: nunca caduca antes).
            if (a.ultimoMotor == null) a.ultimoMotor = motor;
            if (a.aperturaMotor == null) a.aperturaMotor = motor;
            if (a.criticoT != null && a.criticoMotor == null) a.criticoMotor = motor;
            // Medicina tampoco caduca por TTL genérico: su cierre lo declara
            // MedEscalationRunner a las 6 h (confirmada o caducada), no la
            // falta de datos de una fuente.
            if (!a.regla.startsWith("bano_") && !a.regla.startsWith("medicina")
                    && motor - a.ultimoMotor > cfg.ttlS) {
                // la fuente calló: caduca por FALTA DE DATOS, no por mejoría
                if (a.msgs > 0) {
                    Message msg = enviar(a, "expirar", t, null, INFO, true, null);
                    if (msg != null) salida.add(msg);
                }
                cerrar(a, EXPIRADA);
                continue;
            }
            if (a.ackT != null) continue;
            // Perfil simultáneo 112: solo caída con certeza declarada (impacto +
            // tumbado + pre-alarma sin cancelar + inmovilidad declarada) o
            // NECESITO AYUDA confirmado. NUNCA por inactividad, baño o batería.
            if (cfg.simultaneo112) {
                boolean disparar = false;
                if (!a.simultaneoActivo) {
                    if ("caida".equals(a.regla) && CRITICO.equals(a.nivel)
                            && "OBSERVADO".equals(a.fall)
                            && a.stillS != null && a.stillS >= cfg.simultaneo112InmovilidadS
                            && a.criticoMotor != null
                            && motor - a.criticoMotor >= cfg.simultaneo112PrealarmaS) {
                        disparar = true;
                    } else if ("sos".equals(a.regla)
                            && motor - a.aperturaMotor >= cfg.simultaneo112ConfirmacionBotonS) {
                        disparar = true;
                    }
                    if (disparar) a.simultaneoActivo = true;
                }
                if (a.simultaneoActivo && (disparar || (a.proxEscT != null && motor >= a.proxEscT))) {
                    List<String> roles = Arrays.asList(
                            ROL_FAMILIA_1, ROL_FAMILIA_2, ROL_FAMILIA_3, ROL_112);
                    Message msg = enviar(a, "escalar", t, roles, null, true, "simultaneo_112");
                    if (msg != null) salida.add(msg);
                    List<Step> pasos0 = cfg.escalation.get(a.nivel);
                    a.escPaso = pasos0 == null ? 0 : pasos0.size();  // el escalado normal queda consumido
                    a.proxEscT = motor + cfg.simultaneo112RepiteS;
                    continue;
                }
            }
            List<Step> pasos = cfg.escalation.get(a.nivel);
            if (pasos == null) pasos = Collections.emptyList();
            while (!pasos.isEmpty() && a.proxEscT != null && motor >= a.proxEscT) {
                int i = Math.min(a.escPaso, pasos.size() - 1);
                Step paso = pasos.get(i);
                Message msg = enviar(a, "escalar", t, paso.roles, null, true, null);
                if (msg != null) salida.add(msg);
                a.escPaso++;
                if (a.escPaso < pasos.size()) {
                    a.proxEscT = motor + pasos.get(a.escPaso).trasS;
                } else if (paso.repiteCadaS != null) {
                    a.proxEscT = motor + paso.repiteCadaS;
                } else {
                    a.proxEscT = null;
                }
            }
        }
        // Reglas de bienestar de baño (solo familia, nunca 112): cuentan
        // tiempos sobre zonas declaradas; se cierran con eventos de zona.
        if (cfg.banoSinUsoH > 0) {
            for (Map.Entry<String, Long> e : vistoT.entrySet()) {
                String tag = e.getKey();
                if (abiertas.containsKey(tag + "|bano_sin_uso")) continue;
                long desde = ultimoBanoT.containsKey(tag) ? ultimoBanoT.get(tag) : e.getValue();
                if (motor - desde >= cfg.banoSinUsoH * 3600L) {
                    abrirBienestar(tag, "bano_sin_uso", t, salida);
                }
            }
        }
        if (cfg.banoPermanenciaMin > 0) {
            for (Map.Entry<String, Long> e : banoDentroT.entrySet()) {
                String tag = e.getKey();
                if (abiertas.containsKey(tag + "|bano_permanencia")) continue;
                if (motor - e.getValue() >= cfg.banoPermanenciaMin * 60L) {
                    abrirBienestar(tag, "bano_permanencia", t, salida);
                }
            }
        }
        return salida;
    }

    /** Entrada/salida de zona declarada por la fuente; cierra avisos de baño. */
    private List<Message> eventoZona(Event ev, long t) {
        List<Message> salida = new ArrayList<>();
        if (!"bano".equals(ev.zone)) {
            contadores.put("dedupe", contadores.get("dedupe") + 1);
            return salida;
        }
        if ("zone_enter".equals(ev.type)) {
            ultimoBanoT.put(ev.tag, motor);
            banoDentroT.put(ev.tag, motor);
            cerrarBienestar(ev.tag, "bano_sin_uso", t, salida);
            cerrarBienestar(ev.tag, "bano_permanencia", t, salida);
        } else {
            banoDentroT.remove(ev.tag);
            cerrarBienestar(ev.tag, "bano_permanencia", t, salida);
        }
        return salida;
    }

    /** Abre un aviso de bienestar: AVISO bajo, solo familia, sin escalado ni TTL. */
    private void abrirBienestar(String tag, String regla, long t, List<Message> salida) {
        Alert a = new Alert();
        a.id = String.format("A-%04d", ++n);
        a.tag = tag;
        a.regla = regla;
        a.nivel = AVISO;
        a.certeza = "OBSERVADO";       // la regla observó el tiempo declarado
        a.fall = "NOT_INFERRED";       // NUNCA es una caída
        a.openedT = t;
        a.evidenceT = t;
        a.aperturaMotor = motor;
        a.ultimoMotor = motor;
        a.zone = "bano";
        abiertas.put(a.key(), a);
        a.proxEscT = null;             // sin escalado: un aviso, no urgencia
        Message msg = enviar(a, "abrir", t, null, AVISO, true, null);
        if (msg != null) salida.add(msg);
    }

    private void cerrarBienestar(String tag, String regla, long t, List<Message> salida) {
        Alert a = abiertas.get(tag + "|" + regla);
        if (a == null) return;
        if (a.msgs > 0) {
            Message msg = enviar(a, "resolver", t, null, INFO, true, null);
            if (msg != null) salida.add(msg);
        }
        cerrar(a, RESUELTA);
    }

    // ---------------------------------------------------------------- internos

    private static boolean sinFreno(String nivel) {
        return AVISO.equals(nivel) || CRITICO.equals(nivel);
    }

    private void programarEscalado(Alert a, long t) {
        List<Step> pasos = cfg.escalation.get(a.nivel);
        a.escPaso = 0;
        // C3c: los plazos de escalado viven en tiempo motor (base monótona).
        a.proxEscT = (pasos != null && !pasos.isEmpty()) ? motor + pasos.get(0).trasS : null;
    }

    private void cerrar(Alert a, String estado) {
        a.estado = estado;
        abiertas.remove(a.key());
        historial.add(a);
        if (!sinFreno(a.nivel) && cfg.cooldownWatchS > 0 && motor != null) {
            cooldownHasta.put(a.key(), motor + cfg.cooldownWatchS);
        }
    }

    private boolean limitado(String key, long t) {
        ArrayDeque<Long> vc = enviosClave.computeIfAbsent(key, k -> new ArrayDeque<>());
        while (!vc.isEmpty() && t - vc.peekFirst() >= cfg.rateLimitVentanaClaveS) vc.pollFirst();
        while (!enviosGlobal.isEmpty() && t - enviosGlobal.peekFirst() >= cfg.rateLimitVentanaGlobalS)
            enviosGlobal.pollFirst();
        return vc.size() >= cfg.rateLimitPorClave || enviosGlobal.size() >= cfg.rateLimitGlobal;
    }

    private List<String> destinatarios(List<String> roles) {
        List<String> dests = new ArrayList<>();
        for (String rol : roles) {
            List<String> d = cfg.recipients.get(rol);
            if (d == null || d.isEmpty())
                throw new IllegalStateException("sin destinatarios configurados para el rol " + rol);
            dests.addAll(d);
        }
        return dests;
    }

    private String render(Alert a, String accion, String nivel, String reglaTxt) {
        String quien = cfg.personas.get(a.tag);
        if (quien == null) quien = "persona sin identificar (tag " + a.tag + ")";
        String zona = a.zone == null ? null : cfg.zoneNames.getOrDefault(a.zone, a.zone);
        String donde = zona == null ? "" : " en " + zona;
        String regla = reglaTxt != null ? reglaTxt : a.regla;
        switch (accion) {
            case "abrir":
                if ("CANDIDATO".equals(a.certeza))
                    return nivel + ": posible caída de " + quien + donde + " (en verificación automática).";
                if ("datos_ok".equals(regla))
                    return INFO + ": la pulsera de " + quien + " vuelve a dar datos.";
                if ("datos".equals(regla))
                    return nivel + ": sin datos de la pulsera de " + quien + ".";
                if ("boton".equals(regla))
                    return nivel + ": " + quien + " ha pulsado el botón de la pulsera" + donde + ".";
                if ("sos".equals(regla))
                    return nivel + ": " + quien + " ha pulsado AYUDA en su móvil" + donde + ".";
                if ("fence".equals(regla))
                    return nivel + ": " + quien + " ha salido de la zona "
                            + (zona == null ? "conocida" : zona) + ".";
                if ("bano_sin_uso".equals(regla))
                    return nivel + ": " + quien + " lleva muchas horas sin usar el baño"
                            + " (aviso de bienestar, no urgente). Conviene llamarle o pasar a verle.";
                if ("bano_permanencia".equals(regla))
                    return nivel + ": " + quien + " lleva mucho tiempo seguido en el baño"
                            + " (aviso de bienestar, no urgente). Conviene comprobar cómo está.";
                if (regla.startsWith("medicina"))
                    return nivel + ": " + quien + " no ha confirmado su medicina"
                            + (a.label != null && !a.label.isEmpty() ? " (" + a.label + ")" : "")
                            + ". Puede que se la haya tomado y no lo haya marcado;"
                            + " conviene llamarle y preguntarle.";
                String nota = a.notaExtra == null ? "" : " " + a.notaExtra;
                if ("escudo_smishing".equals(regla))
                    return nivel + ": el escudo anti-estafa del móvil de " + quien
                            + " bloqueó un SMS con un enlace de un remitente desconocido."
                            + " Conviene recordarle que no pulse enlaces recibidos por SMS." + nota;
                if ("escudo_llamada".equals(regla))
                    return nivel + ": el escudo anti-estafa del móvil de " + quien
                            + " rechazó una llamada de un número desconocido."
                            + " Si esperaba alguna llamada, conviene comprobarlo." + nota;
                if ("escudo_app".equals(regla))
                    return nivel + ": " + quien + " intentó abrir una app mientras hablaba por"
                            + " teléfono. Es una pauta que se da a veces en estafas guiadas"
                            + " por teléfono; conviene llamarle y preguntarle con quién hablaba." + nota;
                return nivel + ": aviso de " + regla + " de " + quien + donde + ".";
            case "subir":
                return nivel + ": el aviso de " + regla + " de " + quien + donde + " sube de nivel"
                        + ("OBSERVADO".equals(a.certeza) ? " (confirmado por la fuente)." : ".");
            case "escalar":
                if ("simultaneo_112".equals(reglaTxt)) {
                    String causa = "caida".equals(a.regla)
                            ? "caída declarada OBSERVADO por la fuente, sin respuesta en la pre-alarma"
                            : quien + " pidió ayuda con NECESITO AYUDA y no canceló la confirmación";
                    return nivel + ": aviso conjunto a la familia y a servicios de emergencia"
                            + " (perfil configurado, entrega simulada): " + quien + " necesita ayuda"
                            + donde + "; " + causa + ". Dirección registrada: "
                            + cfg.simultaneo112Direccion + ".";
                }
                if (a.regla.equals("sos") || a.regla.equals("boton"))
                    return nivel + ": " + quien + " sigue sin confirmar que está bien" + donde + ".";
                if (a.regla.startsWith("medicina"))
                    return nivel + ": " + quien + " sigue sin confirmar su medicina"
                            + (a.label != null && !a.label.isEmpty() ? " (" + a.label + ")" : "")
                            + ". Conviene llamarle.";
                return nivel + ": el aviso de " + regla + " de " + quien + donde + " sigue sin acuse.";
            case "silenciada":
                return nivel + ": aviso de " + regla + " de " + quien + donde + " (diferido por tormenta).";
            case "resolver":
                if ("fence".equals(regla))
                    return INFO + ": " + quien + " está de nuevo en una zona conocida"
                            + "; se cierra el aviso de salida.";
                if ("bano_sin_uso".equals(regla))
                    return INFO + ": " + quien + " ha usado el baño; se cierra el aviso de bienestar.";
                if ("bano_permanencia".equals(regla))
                    return INFO + ": " + quien + " ha salido del baño; se cierra el aviso de bienestar.";
                if (regla.startsWith("medicina"))
                    return INFO + ": " + quien + " ya confirmó su medicina"
                            + (a.label != null && !a.label.isEmpty() ? " (" + a.label + ")" : "")
                            + "; se cierra el aviso.";
                return INFO + ": el aviso de " + regla + " de " + quien + " se ha resuelto en origen.";
            case "descartar":
                return INFO + ": la posible caída de " + quien + " quedó descartada por la fuente.";
            case "expirar":
                // Mensaje de dispositivo: NUNCA "la persona está bien".
                if ("datos".equals(regla) || "caida".equals(regla)
                        || "inmovilidad".equals(regla) || "boton".equals(regla))
                    return INFO + ": sin datos recientes de la pulsera de " + quien
                            + "; el aviso de " + regla + " se cierra por falta de datos, no por mejoría.";
                if (regla.startsWith("medicina"))
                    return INFO + ": el aviso de medicina sin confirmar de " + quien
                            + (a.label != null && !a.label.isEmpty() ? " (" + a.label + ")" : "")
                            + " se cierra por antigüedad, sin confirmación registrada.";
                // Reglas que no son de pulsera (escudo, sos, bienestar):
                // texto genérico y verdadero; se cierra por tiempo, no por mejoría.
                return INFO + ": el aviso de " + regla + " de " + quien
                        + " se cierra por antigüedad, no por mejoría.";
            default:
                return nivel + ": " + regla + " de " + quien + donde + ".";
        }
    }

    private static String conMarca(String cuerpo) {
        return MARCA + " " + cuerpo + " — " + ETIQUETA;
    }

    private Message enviar(Alert a, String accion, long t, List<String> roles,
                           String nivelMsg, boolean fuerza, String reglaTxt) {
        String nivel = nivelMsg != null ? nivelMsg : a.nivel;
        String key = a.key();
        if (!fuerza && !sinFreno(nivel) && limitado(key, motor)) {
            contadores.put("rate_limit", contadores.get("rate_limit") + 1);
            return null;
        }
        Message msg = new Message();
        msg.alertaId = a.id;
        msg.nivel = nivel;
        msg.accion = accion;
        msg.destinatarios = destinatarios(roles != null ? roles
                : Collections.singletonList(ROL_FAMILIA_1));
        msg.texto = validarTexto(conMarca(render(a, accion, nivel, reglaTxt)));
        msg.t = t;
        msg.certeza = a.certeza;
        msg.prioridadCsi = a.csi == null ? "SIN_CSI" : a.csi ? "POR_VERIFICAR" : "CONFIRMADA_PRESENCIA";
        msg.fall = a.fall;
        msg.evidenciaOrigen = a.label;
        sink.enqueue(msg);
        enviosClave.computeIfAbsent(key, k -> new ArrayDeque<>()).addLast(motor);
        enviosGlobal.addLast(motor);
        a.msgs++;
        return msg;
    }

    // ------------------------------------------------------------------
    // Persistencia (C3, auditoría 9 dic): el estado del motor sobrevive al
    // reinicio del móvil. Sin esto el escalado a familia 1+2 se perdía si
    // el SOS llegaba con la pantalla cerrada o el móvil se reiniciaba.
    //
    // Formato de TEXTO plano (sin org.json: el motor es Java puro y sus
    // tests corren en JVM sin Android). Una línea por dato, campos por
    // tabulador, textos con URLEncoder (nunca contienen tabuladores).
    // importState NUNCA lanza: una línea corrupta se ignora, no tumba el
    // arranque del móvil del mayor. Lo que no se persiste (declarado):
    // historial de alertas cerradas y contadores de métricas.
    // C3c: se persisten también el tiempo motor y su ancla monótona, para
    // que el escalado/TTL sobreviva al reinicio sin depender de la pared.
    // ------------------------------------------------------------------

    private static final String STATE_MAGIC = "LZENG1";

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

    private static String num(long v) { return Long.toString(v); }

    private static String numOr(Long v) { return v == null ? "-1" : Long.toString(v); }

    private static long parseLong(String v, long def) {
        try {
            return Long.parseLong(v);
        } catch (NumberFormatException e) {
            return def;
        }
    }

    /** Estado serializado (ver formato arriba). Lo guarda AlertCenter en LazarilloStore. */
    public String exportState() {
        StringBuilder b = new StringBuilder(1024);
        b.append(STATE_MAGIC).append('\n');
        b.append("reloj\t").append(numOr(reloj)).append('\n');
        b.append("motor\t").append(numOr(motor)).append('\n');
        b.append("monoancla\t").append(numOr(monoAncla)).append('\n');
        b.append("motorancla\t").append(numOr(motorAncla)).append('\n');
        b.append("boot\t").append(numOr(boot)).append('\n');
        b.append("n\t").append(n).append('\n');
        for (Map.Entry<String, Long> e : cooldownHasta.entrySet()) {
            b.append("cooldown\t").append(enc(e.getKey())).append('\t').append(num(e.getValue())).append('\n');
        }
        for (Map.Entry<String, Long> e : puntualUltimo.entrySet()) {
            int sup = puntualSuprimidos.containsKey(e.getKey()) ? puntualSuprimidos.get(e.getKey()) : 0;
            b.append("puntual\t").append(enc(e.getKey())).append('\t').append(num(e.getValue()))
                    .append('\t').append(sup).append('\n');
        }
        for (Map.Entry<String, Long> e : vistoT.entrySet()) {
            b.append("visto\t").append(enc(e.getKey())).append('\t').append(num(e.getValue())).append('\n');
        }
        for (Map.Entry<String, Long> e : ultimoBanoT.entrySet()) {
            b.append("banouso\t").append(enc(e.getKey())).append('\t').append(num(e.getValue())).append('\n');
        }
        for (Map.Entry<String, Long> e : banoDentroT.entrySet()) {
            b.append("banodentro\t").append(enc(e.getKey())).append('\t').append(num(e.getValue())).append('\n');
        }
        for (Map.Entry<String, ArrayDeque<Long>> e : enviosClave.entrySet()) {
            b.append("envclave\t").append(enc(e.getKey())).append('\t').append(dequeTxt(e.getValue())).append('\n');
        }
        b.append("envglobal\t").append(dequeTxt(enviosGlobal)).append('\n');
        for (Alert a : abiertas.values()) {
            b.append("alert")
                    .append('\t').append(enc(a.id))
                    .append('\t').append(enc(a.tag))
                    .append('\t').append(enc(a.regla))
                    .append('\t').append(enc(a.nivel))
                    .append('\t').append(enc(a.certeza))
                    .append('\t').append(enc(a.fall))
                    .append('\t').append(enc(a.estado))
                    .append('\t').append(num(a.openedT))
                    .append('\t').append(num(a.evidenceT))
                    .append('\t').append(enc(a.ackQuien))
                    .append('\t').append(numOr(a.ackT))
                    .append('\t').append(a.msgs)
                    .append('\t').append(enc(a.zone))
                    .append('\t').append(numOr(a.stillS))
                    .append('\t').append(a.csi == null ? "-1" : a.csi ? "1" : "0")
                    .append('\t').append(enc(a.label))
                    .append('\t').append(numOr(a.pendiente))
                    .append('\t').append(enc(a.notaExtra))
                    .append('\t').append(numOr(a.criticoT))
                    .append('\t').append(a.simultaneoActivo ? "1" : "0")
                    .append('\t').append(a.escPaso)
                    .append('\t').append(numOr(a.proxEscT))
                    .append('\t').append(numOr(a.aperturaMotor))
                    .append('\t').append(numOr(a.ultimoMotor))
                    .append('\t').append(numOr(a.criticoMotor))
                    .append('\n');
        }
        return b.toString();
    }

    private static String dequeTxt(ArrayDeque<Long> d) {
        StringBuilder b = new StringBuilder();
        for (Long v : d) {
            if (b.length() > 0) b.append(',');
            b.append(v);
        }
        return b.toString();
    }

    /** Restaura lo exportado por exportState. Tolerante: líneas malas se saltan. */
    public void importState(String state) {
        if (state == null) return;
        String[] lines = state.split("\n");
        if (lines.length == 0 || !STATE_MAGIC.equals(lines[0])) return;
        for (int i = 1; i < lines.length; i++) {
            try {
                importLine(lines[i]);
            } catch (RuntimeException ignored) {
                // Una línea corrupta no puede impedir el arranque del motor.
            }
        }
        // Estado exportado por una versión anterior (C3b o antes): sin
        // ancla. El tiempo motor se siembra del reloj persistido para que
        // los plazos restaurados sigan contando en su misma base (C3c).
        if (motor == null && reloj != null) motor = reloj;
    }

    private void importLine(String line) {
        if (line == null || line.isEmpty()) return;
        String[] f = line.split("\t", -1);
        switch (f[0]) {
            case "reloj":
                if (f.length >= 2 && !"-1".equals(f[1])) reloj = parseLong(f[1], 0);
                break;
            case "motor":
                if (f.length >= 2 && !"-1".equals(f[1])) motor = parseLong(f[1], 0);
                break;
            case "monoancla":
                if (f.length >= 2 && !"-1".equals(f[1])) monoAncla = parseLong(f[1], 0);
                break;
            case "motorancla":
                if (f.length >= 2 && !"-1".equals(f[1])) motorAncla = parseLong(f[1], 0);
                break;
            case "boot":
                if (f.length >= 2 && !"-1".equals(f[1])) boot = parseLong(f[1], 0);
                break;
            case "n":
                if (f.length >= 2) n = (int) parseLong(f[1], 0);
                break;
            case "cooldown":
                if (f.length >= 3 && dec(f[1]) != null) cooldownHasta.put(dec(f[1]), parseLong(f[2], 0));
                break;
            case "puntual":
                if (f.length >= 4 && dec(f[1]) != null) {
                    puntualUltimo.put(dec(f[1]), parseLong(f[2], 0));
                    puntualSuprimidos.put(dec(f[1]), (int) parseLong(f[3], 0));
                }
                break;
            case "visto":
                if (f.length >= 3 && dec(f[1]) != null) vistoT.put(dec(f[1]), parseLong(f[2], 0));
                break;
            case "banouso":
                if (f.length >= 3 && dec(f[1]) != null) ultimoBanoT.put(dec(f[1]), parseLong(f[2], 0));
                break;
            case "banodentro":
                if (f.length >= 3 && dec(f[1]) != null) banoDentroT.put(dec(f[1]), parseLong(f[2], 0));
                break;
            case "envclave":
                if (f.length >= 3 && dec(f[1]) != null) enviosClave.put(dec(f[1]), parseDeque(f[2]));
                break;
            case "envglobal":
                if (f.length >= 2) {
                    ArrayDeque<Long> d = parseDeque(f[1]);
                    enviosGlobal.addAll(d);
                }
                break;
            case "alert":
                importAlert(f);
                break;
            default:
                break;
        }
    }

    private static ArrayDeque<Long> parseDeque(String txt) {
        ArrayDeque<Long> d = new ArrayDeque<>();
        if (txt == null || txt.isEmpty()) return d;
        for (String v : txt.split(",")) {
            try {
                d.addLast(Long.parseLong(v));
            } catch (NumberFormatException ignored) {}
        }
        return d;
    }

    private void importAlert(String[] f) {
        if (f.length < 23) return;
        Alert a = new Alert();
        a.id = dec(f[1]);
        a.tag = dec(f[2]);
        a.regla = dec(f[3]);
        a.nivel = dec(f[4]);
        a.certeza = dec(f[5]);
        a.fall = dec(f[6]);
        a.estado = dec(f[7]);
        if (a.id == null || a.tag == null || a.regla == null || a.nivel == null) return;
        if (!ORDEN.contains(a.nivel)) return; // nivel desconocido: no restaurar
        a.openedT = parseLong(f[8], 0);
        a.evidenceT = parseLong(f[9], 0);
        a.ackQuien = dec(f[10]);
        a.ackT = "-1".equals(f[11]) ? null : parseLong(f[11], 0);
        a.msgs = (int) parseLong(f[12], 0);
        a.zone = dec(f[13]);
        a.stillS = "-1".equals(f[14]) ? null : parseLong(f[14], 0);
        a.csi = "-1".equals(f[15]) ? null : "1".equals(f[15]);
        a.label = dec(f[16]);
        a.pendiente = "-1".equals(f[17]) ? null : parseLong(f[17], 0);
        a.notaExtra = dec(f[18]);
        a.criticoT = "-1".equals(f[19]) ? null : parseLong(f[19], 0);
        a.simultaneoActivo = "1".equals(f[20]);
        a.escPaso = (int) parseLong(f[21], 0);
        a.proxEscT = "-1".equals(f[22]) ? null : parseLong(f[22], 0);
        // C3c: marcas en tiempo motor (ausentes en estados de versiones
        // anteriores: null = el plazo reinicia en el primer tick, lado seguro).
        if (f.length >= 26) {
            a.aperturaMotor = "-1".equals(f[23]) ? null : parseLong(f[23], 0);
            a.ultimoMotor = "-1".equals(f[24]) ? null : parseLong(f[24], 0);
            a.criticoMotor = "-1".equals(f[25]) ? null : parseLong(f[25], 0);
        }
        abiertas.put(a.key(), a);
    }
}
