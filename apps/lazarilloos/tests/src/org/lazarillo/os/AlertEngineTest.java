package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.Test;

import org.lazarillo.os.alerts.AlertEngine;
import org.lazarillo.os.alerts.AlertEngine.Alert;
import org.lazarillo.os.alerts.AlertEngine.Config;
import org.lazarillo.os.alerts.AlertEngine.Event;
import org.lazarillo.os.alerts.AlertEngine.Message;
import org.lazarillo.os.alerts.AlertEngine.SimulatedQueue;
import org.lazarillo.os.alerts.AlertEngine.Step;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Mejora 5: escalado de alertas por niveles. Port de MotorAlertas (policy.py);
 * todo con reloj inyectado, sin red ni destinatarios reales.
 */
public class AlertEngineTest {

    private static Config cfg() {
        Config c = new Config();
        Map<String, List<String>> rec = new HashMap<>();
        rec.put(AlertEngine.ROL_CONFIRMACION_MAYOR, Collections.singletonList("pantalla-mayor"));
        rec.put(AlertEngine.ROL_FAMILIA_1, Collections.singletonList("hija-ana"));
        rec.put(AlertEngine.ROL_FAMILIA_2, Collections.singletonList("hijo-luis"));
        rec.put(AlertEngine.ROL_FAMILIA_3, Collections.singletonList("vecina-maria"));
        c.recipients = rec;
        c.personas.put("7", "Carmen");
        c.zoneNames.put("cocina", "la cocina");
        return c;
    }

    private static Event ev(String source, String type, String tag, long evidenceT) {
        Event e = new Event();
        e.source = source;
        e.type = type;
        e.tag = tag;
        e.evidenceT = evidenceT;
        return e;
    }

    @Test
    public void sosEscalatesConfirmationThenFamily() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        List<Message> first = eng.procesar(ev("sos", "pulsado", "7", 1000), 1000);
        assertEquals(1, first.size());
        assertEquals(AlertEngine.AVISO, first.get(0).nivel);
        assertEquals(Collections.singletonList("hija-ana"), first.get(0).destinatarios);
        assertTrue(first.get(0).texto.contains("Carmen"));

        // 30 s sin confirmación: paso 1 = confirmación en la pantalla del mayor.
        List<Message> at30 = eng.tick(1030);
        assertEquals(1, at30.size());
        assertEquals("escalar", at30.get(0).accion);
        assertEquals(Collections.singletonList("pantalla-mayor"), at30.get(0).destinatarios);

        // 930 s después: familia 1+2.
        List<Message> at930 = eng.tick(1960);
        assertEquals(1, at930.size());
        assertEquals(Arrays.asList("hija-ana", "hijo-luis"), at930.get(0).destinatarios);

        // No hay más pasos: nunca 112 por defecto.
        assertTrue(eng.tick(4000).isEmpty());
        for (Message m : q.messages) {
            for (String d : m.destinatarios) assertFalse(d.contains("112"));
        }
    }

    @Test
    public void ackStopsEscalation() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("sos", "pulsado", "7", 1000), 1000);
        String id = eng.abiertas().get(0).id;
        assertTrue(eng.ack(id, 1010, "hija-ana"));
        assertTrue(eng.tick(1030).isEmpty());
        assertTrue(eng.tick(2000).isEmpty());
        assertEquals(1, q.messages.size());  // solo el primer aviso
    }

    @Test
    public void criticoEscalatesAndRepeatsUntilAck() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("band", "fall_confirmed", "7", 1000), 1000);
        assertEquals(AlertEngine.CRITICO, q.messages.get(0).nivel);
        assertEquals("OBSERVADO", q.messages.get(0).fall);

        List<Message> at120 = eng.tick(1120);  // familia 1
        assertEquals(Collections.singletonList("hija-ana"), at120.get(0).destinatarios);
        List<Message> at300 = eng.tick(1420);  // familia 1+2+3
        assertEquals(Arrays.asList("hija-ana", "hijo-luis", "vecina-maria"),
                at300.get(0).destinatarios);
        List<Message> repeat = eng.tick(2020); // repite cada 600 s
        assertEquals(1, repeat.size());
        assertEquals("escalar", repeat.get(0).accion);
    }

    @Test
    public void candidatoSeAnunciaEnVerificacionYSeDescarta() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("band", "fall_candidate", "7", 1000), 1000);
        assertEquals(AlertEngine.VIGILANCIA, q.messages.get(0).nivel);
        assertTrue(q.messages.get(0).texto.contains("en verificación automática"));
        assertEquals("CANDIDATO", q.messages.get(0).fall);

        List<Message> out = eng.procesar(ev("band", "fall_normal", "7", 1010), 1010);
        assertEquals(1, out.size());
        assertEquals("descartar", out.get(0).accion);
        assertEquals(AlertEngine.DESCARTADA, eng.historial.get(0).estado);
        assertTrue(eng.abiertas().isEmpty());
    }

    @Test
    public void subidaDeNivelReusaLaMismaAlerta() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("band", "fall_candidate", "7", 1000), 1000);
        List<Message> up = eng.procesar(ev("band", "fall_confirmed", "7", 1005), 1005);
        assertEquals(1, eng.abiertas().size());
        assertEquals(AlertEngine.CRITICO, eng.abiertas().get(0).nivel);
        assertEquals("subir", up.get(0).accion);
    }

    @Test
    public void evidenciaViejaODelFuturoSeRechaza() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        assertTrue(eng.procesar(ev("sos", "pulsado", "7", 900), 1000).isEmpty()); // 100 s vieja
        assertTrue(eng.procesar(ev("sos", "pulsado", "7", 1060), 1000).isEmpty()); // futura
        assertEquals(Integer.valueOf(2), eng.contadores.get("stale"));
        assertTrue(eng.abiertas().isEmpty());
    }

    @Test
    public void sinTagSeRechazaEnVozAlta() {
        AlertEngine eng = new AlertEngine(cfg(), new SimulatedQueue());
        try {
            eng.procesar(ev("sos", "pulsado", null, 1000), 1000);
            fail("debía lanzar");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage().contains("identidad"));
        }
        assertEquals(Integer.valueOf(1), eng.contadores.get("rechazados"));
    }

    @Test
    public void ttlCierraExpiradaPorFaltaDeDatosNoPorMejoria() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("band", "button", "7", 1000), 1000);
        List<Message> out = eng.tick(1000 + 3601);
        assertEquals(1, out.size());
        assertEquals("expirar", out.get(0).accion);
        assertTrue(out.get(0).texto.contains("falta de datos"));
        assertFalse(out.get(0).texto.contains("está bien"));
        assertEquals(AlertEngine.EXPIRADA, eng.historial.get(0).estado);
    }

    @Test
    public void avisoYCriticoNuncaSeLimitanPeroVigilanciaSi() {
        Config c = cfg();
        c.rateLimitPorClave = 4;      // 2 ciclos (abrir+resolver) llenan la ventana
        c.rateLimitVentanaClaveS = 3600;
        c.cooldownWatchS = 0;         // cooldown aparte: aquí solo medimos el rate-limit
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        // 3 inmovilidades (VIGILANCIA) del mismo tag/regla: la 3ª se frena.
        eng.procesar(ev("band", "inmovilidad", "7", 1000), 1000);
        eng.procesar(ev("band", "sin_inmovilidad", "7", 1001), 1001);
        eng.procesar(ev("band", "inmovilidad", "7", 1002), 1002);
        eng.procesar(ev("band", "sin_inmovilidad", "7", 1003), 1003);
        int antes = q.messages.size();
        eng.procesar(ev("band", "inmovilidad", "7", 1004), 1004);
        // abrir + resolver = 2 por ciclo; la tercera apertura queda rate-limitada
        assertEquals(antes, q.messages.size());
        assertEquals(Integer.valueOf(1), eng.contadores.get("rate_limit"));

        // Un SOS (AVISO) con el mismo tag nunca se frena.
        List<Message> sos = eng.procesar(ev("sos", "pulsado", "7", 1005), 1005);
        assertEquals(1, sos.size());
    }

    @Test
    public void cooldownDifiereElMensajePeroLaAlertaExiste() {
        Config c = cfg();
        c.cooldownWatchS = 1800;
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        eng.procesar(ev("band", "inmovilidad", "7", 1000), 1000);
        eng.procesar(ev("band", "sin_inmovilidad", "7", 1010), 1010);  // resuelta, cooldown 1800
        List<Message> reopen = eng.procesar(ev("band", "inmovilidad", "7", 1020), 1020);
        assertTrue(reopen.isEmpty());                       // mensaje diferido
        assertEquals(1, eng.abiertas().size());             // la alerta EXISTE
        assertEquals(Integer.valueOf(1), eng.contadores.get("cooldown"));
        List<Message> later = eng.tick(1010 + 1800);
        assertEquals(1, later.size());
        assertEquals("silenciada", later.get(0).accion);
    }

    @Test
    public void sinDestinatariosFallaEnVozAlta() {
        Config c = new Config();  // recipients vacío
        AlertEngine eng = new AlertEngine(c, new SimulatedQueue());
        try {
            eng.procesar(ev("sos", "pulsado", "7", 1000), 1000);
            fail("debía lanzar por rol sin destinatarios");
        } catch (IllegalStateException e) {
            assertTrue(e.getMessage().contains("sin destinatarios"));
        }
    }

    @Test
    public void identidadNuncaAdivinada() {
        Config c = cfg();
        c.personas.clear();
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        eng.procesar(ev("sos", "pulsado", "99", 1000), 1000);
        assertTrue(q.messages.get(0).texto.contains("persona sin identificar (tag 99)"));
    }

    @Test
    public void csiSoloAnotaPrioridadNuncaSuprime() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event e = ev("sos", "pulsado", "7", 1000);
        e.csi = Boolean.TRUE;
        eng.procesar(e, 1000);
        assertEquals("POR_VERIFICAR", q.messages.get(0).prioridadCsi);
        assertEquals(1, q.messages.size());  // el aviso salió igual
    }

    @Test
    public void textosLlevanMarcaSimuladoYEtiqueta() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("sos", "pulsado", "7", 1000), 1000);
        String texto = q.messages.get(0).texto;
        assertTrue(texto.startsWith(AlertEngine.MARCA));
        assertTrue(texto.contains(AlertEngine.ETIQUETA));
        AlertEngine.validarTexto(texto);  // no lanza
    }

    @Test
    public void destinatarioNoSimbolicoSeRechaza() {
        Config c = cfg();
        c.recipients.put(AlertEngine.ROL_FAMILIA_1, Collections.singletonList("+34600000000"));
        try {
            new AlertEngine(c, new SimulatedQueue());
            fail("debía rechazar un teléfono como destinatario");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage().contains("no simbólico"));
        }
    }

    @Test
    public void lenguajeClinicoSeRechaza() {
        try {
            AlertEngine.validarTexto(AlertEngine.MARCA + " Se ha caido. " + AlertEngine.ETIQUETA);
            fail("debía rechazar 'se ha caido'");
        } catch (IllegalStateException expected) {
        }
        try {
            AlertEngine.validarTexto("sin marca");
            fail("debía exigir la marca");
        } catch (IllegalStateException expected) {
        }
    }

    @Test
    public void paso112SoloConConfiguracionExplicita() {
        Config c = cfg();
        c.recipients.put(AlertEngine.ROL_112, Collections.singletonList("emergencias"));
        c.escalation.get(AlertEngine.CRITICO).add(
                new Step(900, Collections.singletonList(AlertEngine.ROL_112)));
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        eng.procesar(ev("band", "fall_confirmed", "7", 1000), 1000);
        eng.tick(1120);
        eng.tick(1420);
        List<Message> last = eng.tick(1000 + 120 + 300 + 900);
        // el último paso configurado (tras el 3º, 900 s después) va a emergencias
        boolean vio112 = false;
        for (Message m : q.messages) if (m.destinatarios.contains("emergencias")) vio112 = true;
        assertFalse(last.isEmpty());
        assertTrue("112 llega solo como último paso configurado", vio112);
    }

    // ---------------- Perfil simultáneo 112 (decisión de Nico, 8-dic-2026) ----

    private static Config cfg112() {
        Config c = cfg();
        c.simultaneo112 = true;
        c.simultaneo112Consentimiento = true;
        c.simultaneo112Direccion = "Calle Ejemplo 1, 2A, Gijón";
        c.recipients.put(AlertEngine.ROL_112, Collections.singletonList("emergencias"));
        return c;
    }

    private static boolean vioDestinatario(SimulatedQueue q, String d) {
        for (Message m : q.messages) if (m.destinatarios.contains(d)) return true;
        return false;
    }

    @Test
    public void simultaneo112ExigeConsentimientoDireccionYRol() {
        Config c = cfg112();
        c.simultaneo112Consentimiento = false;
        try {
            new AlertEngine(c, new SimulatedQueue());
            fail("debía exigir consentimiento registrado");
        } catch (IllegalArgumentException expected) {
        }
        c = cfg112();
        c.simultaneo112Direccion = "";
        try {
            new AlertEngine(c, new SimulatedQueue());
            fail("debía exigir dirección guardada");
        } catch (IllegalArgumentException expected) {
        }
        c = cfg112();
        c.recipients.remove(AlertEngine.ROL_112);
        try {
            new AlertEngine(c, new SimulatedQueue());
            fail("debía exigir destinatarios para emergencias_112");
        } catch (IllegalArgumentException expected) {
        }
    }

    @Test
    public void caidaCertaDisparaAvisoConjuntoFamiliaY112() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg112(), q);
        Event e = ev("band", "fall_confirmed", "7", 1000);
        e.stillS = 65L;   // 60 s sin movimiento, declarado por la fuente
        eng.procesar(e, 1000);
        assertFalse("antes de la pre-alarma no hay 112", vioDestinatario(q, "emergencias"));

        List<Message> fired = eng.tick(1025);   // 25 s de pre-alarma sin cancelar
        assertEquals(1, fired.size());
        Message m = fired.get(0);
        assertTrue(m.destinatarios.contains("hija-ana"));
        assertTrue(m.destinatarios.contains("hijo-luis"));
        assertTrue(m.destinatarios.contains("vecina-maria"));
        assertTrue(m.destinatarios.contains("emergencias"));
        assertTrue(m.texto.contains(AlertEngine.MARCA));
        assertTrue(m.texto.contains("aviso conjunto"));
        assertTrue(m.texto.contains("OBSERVADO"));
        assertTrue(m.texto.contains("Calle Ejemplo 1, 2A, Gijón"));

        // Repite cada 600 s hasta que alguien dé acuse; no vuelve al escalado normal.
        List<Message> rep = eng.tick(1625);
        assertEquals(1, rep.size());
        assertTrue(rep.get(0).destinatarios.contains("emergencias"));
    }

    @Test
    public void caidaSinInmovilidadDeclaradaNoDispara112() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg112(), q);
        Event e = ev("band", "fall_confirmed", "7", 1000);
        e.stillS = 10L;   // la fuente NO declara 60 s de inmovilidad
        eng.procesar(e, 1000);
        eng.tick(1025);
        eng.tick(1120);
        eng.tick(5000);
        assertFalse("sin inmovilidad declarada nunca hay 112", vioDestinatario(q, "emergencias"));
        // el escalado normal sigue funcionando (familia)
        assertTrue(vioDestinatario(q, "hija-ana"));
    }

    @Test
    public void ackAntesDelUmbralFrenaElSimultaneo() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg112(), q);
        Event e = ev("band", "fall_confirmed", "7", 1000);
        e.stillS = 65L;
        eng.procesar(e, 1000);
        String id = eng.abiertas().get(0).id;
        assertTrue(eng.ack(id, 1010, "hija-ana"));
        List<Message> out = eng.tick(1030);
        assertTrue(out.isEmpty());
        assertFalse(vioDestinatario(q, "emergencias"));
    }

    @Test
    public void sosConfirmadoDisparaSimultaneoYCanceladoNo() {
        // Caso 2: NECESITO AYUDA + 10 s sin cancelar.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg112(), q);
        eng.procesar(ev("sos", "pulsado", "7", 1000), 1000);
        eng.tick(1009);
        assertFalse("a los 9 s aún no", vioDestinatario(q, "emergencias"));
        List<Message> fired = eng.tick(1010);
        assertEquals(1, fired.size());
        assertTrue(fired.get(0).destinatarios.contains("emergencias"));
        assertTrue(fired.get(0).destinatarios.contains("hija-ana"));
        assertTrue(fired.get(0).texto.contains("NECESITO AYUDA"));

        // Cancelado dentro de la ventana: no sale nada al 112.
        SimulatedQueue q2 = new SimulatedQueue();
        AlertEngine eng2 = new AlertEngine(cfg112(), q2);
        eng2.procesar(ev("sos", "pulsado", "7", 1000), 1000);
        eng2.procesar(ev("sos", "cancelado", "7", 1005), 1005);
        assertTrue(eng2.tick(1010).isEmpty());
        assertFalse(vioDestinatario(q2, "emergencias"));
    }

    @Test
    public void inmovilidadYBanoNuncaDisparan112() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg112(), q);
        eng.procesar(ev("band", "inmovilidad", "7", 1000), 1000);
        eng.tick(2000);
        eng.tick(5000);
        assertFalse(vioDestinatario(q, "emergencias"));
    }

    @Test
    public void porDefectoEl112NoExiste() {
        // Sin activar el perfil, ni una caída con toda la certeza llega al 112.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event e = ev("band", "fall_confirmed", "7", 1000);
        e.stillS = 600L;
        eng.procesar(e, 1000);
        eng.tick(2000);
        eng.tick(9000);
        assertFalse(vioDestinatario(q, "emergencias"));
    }

    // ---------------- Reglas de bienestar de baño (solo familia, nunca 112) ----

    private static Event zona(String tag, String type, long evidenceT) {
        Event e = ev("band", type, tag, evidenceT);
        e.zone = "bano";
        return e;
    }

    @Test
    public void sinUsoDelBanoEn24hAbreAvisoBienestar() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(zona("7", "zone_enter", 1000), 1000);   // último uso conocido
        eng.procesar(zona("7", "zone_exit", 1600), 1600);    // salió: no es permanencia
        assertTrue(eng.tick(1000 + 24 * 3600 - 1).isEmpty());
        List<Message> out = eng.tick(1000 + 24 * 3600);
        assertEquals(1, out.size());
        Message m = out.get(0);
        assertEquals(AlertEngine.AVISO, m.nivel);
        assertEquals("NOT_INFERRED", m.fall);   // nunca es una caída
        assertEquals(Collections.singletonList("hija-ana"), m.destinatarios);  // solo familia
        assertTrue(m.texto.contains("sin usar el baño"));
        assertTrue(m.texto.contains("bienestar"));
        assertTrue(m.texto.contains(AlertEngine.MARCA));
        // Sin escalado ni caducidad por silencio: sigue abierto hasta que use el baño.
        assertTrue(eng.tick(1000 + 24 * 3600 + 7200).isEmpty());
        assertEquals(1, eng.abiertas().size());
        // Usar el baño lo cierra con mensaje INFO.
        List<Message> close = eng.procesar(zona("7", "zone_enter", 1000 + 24 * 3600 + 8000),
                1000 + 24 * 3600 + 8000);
        assertEquals(1, close.size());
        assertEquals(AlertEngine.INFO, close.get(0).nivel);
        assertTrue(close.get(0).texto.contains("ha usado el baño"));
        assertTrue(eng.abiertas().isEmpty());
    }

    @Test
    public void elContadorDeBanoSeReiniciaConCadaUso() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(zona("7", "zone_enter", 1000), 1000);
        eng.procesar(zona("7", "zone_exit", 1600), 1600);
        eng.tick(1000 + 23 * 3600);
        assertTrue(q.messages.isEmpty());
        eng.procesar(zona("7", "zone_enter", 1000 + 23 * 3600), 1000 + 23 * 3600);
        eng.procesar(zona("7", "zone_exit", 1000 + 23 * 3600 + 600), 1000 + 23 * 3600 + 600);
        assertTrue("el uso reinicia las 24 h",
                eng.tick(1000 + 23 * 3600 + 23 * 3600).isEmpty());
        assertEquals(1, eng.tick(1000 + 23 * 3600 + 24 * 3600).size());
    }

    @Test
    public void permanenciaLargaEnElBanoAvisaYLaSalidaCierra() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(zona("7", "zone_enter", 1000), 1000);
        assertTrue(eng.tick(1000 + 44 * 60).isEmpty());
        List<Message> out = eng.tick(1000 + 45 * 60);
        assertEquals(1, out.size());
        assertTrue(out.get(0).texto.contains("mucho tiempo seguido en el baño"));
        assertEquals(Collections.singletonList("hija-ana"), out.get(0).destinatarios);
        List<Message> close = eng.procesar(zona("7", "zone_exit", 1000 + 50 * 60), 1000 + 50 * 60);
        assertEquals(1, close.size());
        assertTrue(close.get(0).texto.contains("ha salido del baño"));
        assertTrue(eng.abiertas().isEmpty());
        // No reabre después: ya salió.
        assertTrue(eng.tick(1000 + 120 * 60).isEmpty());
    }

    @Test
    public void permanenciaCortaNoAvisa() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(zona("7", "zone_enter", 1000), 1000);
        eng.procesar(zona("7", "zone_exit", 1000 + 10 * 60), 1000 + 10 * 60);
        assertTrue(eng.tick(1000 + 90 * 60).isEmpty());
    }

    @Test
    public void banoConfigurableYNunca112NiPantallaMayor() {
        Config c = cfg112();   // incluso con el perfil simultáneo 112 ACTIVO
        c.banoSinUsoH = 2;
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        eng.procesar(zona("7", "zone_enter", 1000), 1000);
        eng.procesar(zona("7", "zone_exit", 1600), 1600);
        assertTrue(eng.tick(1000 + 2 * 3600 - 60).isEmpty());
        List<Message> out = eng.tick(1000 + 2 * 3600);
        assertEquals(1, out.size());
        assertFalse(vioDestinatario(q, "emergencias"));
        assertFalse(vioDestinatario(q, "pantalla-mayor"));
        assertEquals(Collections.singletonList("hija-ana"), out.get(0).destinatarios);
        // Y el perfil simultáneo NO lo toca aunque pase cualquier ventana.
        eng.tick(1000 + 2 * 3600 + 900);
        assertFalse(vioDestinatario(q, "emergencias"));
    }

    @Test
    public void zonaQueNoEsBanoSeIgnora() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event e = ev("band", "zone_enter", "7", 1000);
        e.zone = "cocina";
        assertTrue(eng.procesar(e, 1000).isEmpty());
        assertTrue(eng.abiertas().isEmpty());
    }

    // ---------------- C3c (auditoría 9 dic): reloj monótono ----------------
    // El móvil puede arrancar con la hora ATRÁS y NTP corregirla de golpe.
    // Con la pared como base, eso disparaba el escalado de un SOS vivo a
    // los pocos segundos reales (NO-FAV del auditor). Ahora escalado y TTL
    // corren en tiempo motor (base monótona con ancla persistida).

    @Test
    public void saltoDeHoraNoAdelantaElEscaladoDeUnSosVivo() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        long pared = 1000, mono = 500;
        eng.procesar(ev("sos", "pulsado", "7", pared), pared, mono);

        // 20 s reales después, NTP corrige la pared +600 s de golpe: nada.
        assertTrue(eng.tick(pared + 600, mono + 20).isEmpty());
        // El paso 1 (30 s) sale a los 30 s REALES, no por la pared.
        assertTrue(eng.tick(pared + 629, mono + 29).isEmpty());
        List<Message> paso1 = eng.tick(pared + 630, mono + 30);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
        // Y la familia (paso +930 s) a los 960 s reales.
        assertTrue(eng.tick(pared + 3000, mono + 959).isEmpty());
        List<Message> paso2 = eng.tick(pared + 3000, mono + 960);
        assertEquals(1, paso2.size());
        assertEquals(Arrays.asList("hija-ana", "hijo-luis"), paso2.get(0).destinatarios);
    }

    @Test
    public void saltoDeHoraNoCaducaUnSosVivoPorTtl() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        long pared = 1000, mono = 500;
        eng.procesar(ev("sos", "pulsado", "7", pared), pared, mono);
        // La pared salta +5000 s (> ttl 3600): con base pared el SOS caducaba.
        assertTrue(eng.tick(pared + 5000, mono + 20).isEmpty());
        assertEquals(1, eng.abiertas().size());
        // El TTL corre en tiempo real (monótono): a los 3600 s reales sí
        // caduca por FALTA DE DATOS.
        List<Message> exp = eng.tick(pared + 6000, mono + 20 + 3601);
        assertEquals(1, exp.size());
        assertEquals("expirar", exp.get(0).accion);
        assertTrue(eng.abiertas().isEmpty());
    }

    @Test
    public void retrocesoDeLaParedNoCongelaElEscalado() {
        // C3b clampaba la pared y el escalado se quedaba quieto hasta que la
        // hora le alcanzara. C3c: el monótono avanza y el escalado NO se
        // congela.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("sos", "pulsado", "7", 1000), 1000, 500);
        List<Message> paso1 = eng.tick(970, 530);   // pared atrás, 30 s reales
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
        List<Message> paso2 = eng.tick(940, 500 + 960);
        assertEquals(1, paso2.size());
        assertEquals(Arrays.asList("hija-ana", "hijo-luis"), paso2.get(0).destinatarios);
    }

    @Test
    public void cooldownDiferidoSigueAlMonotono() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("band", "inmovilidad", "7", 1000), 1000, 500);
        eng.procesar(ev("band", "sin_inmovilidad", "7", 1000), 1000, 500); // cooldown 1800
        // Reabre dentro del cooldown: el mensaje se difiere al fin del cooldown.
        assertTrue(eng.procesar(ev("band", "inmovilidad", "7", 1010), 1010, 510).isEmpty());
        assertEquals(1, eng.abiertas().size());
        // La pared salta +5000 s: NO dispara el diferido antes de tiempo.
        assertTrue(eng.tick(6010, 610).isEmpty());
        // Y un retroceso de la pared tampoco lo congela: sale a los 1800 s
        // reales desde el cierre.
        assertTrue(eng.tick(900, 500 + 1799).isEmpty());
        List<Message> sale = eng.tick(890, 500 + 1800);
        assertEquals(1, sale.size());
        assertEquals("silenciada", sale.get(0).accion);
    }

    @Test
    public void avisoPuntualCuentaSuVentanaEnMonotono() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("escudo", "sms_bloqueado", "7", 1000), 1000, 500);
        assertEquals(1, q.messages.size());
        // La pared salta +20000 s (> escudoCooldown 4 h): la ventana NO vence.
        assertTrue(eng.procesar(ev("escudo", "sms_bloqueado", "7", 21000), 21000, 560).isEmpty());
        assertEquals(1, q.messages.size());
        // A las 4 h reales sí vuelve a salir, con el recuento silenciado.
        List<Message> otra = eng.procesar(ev("escudo", "sms_bloqueado", "7", 22000), 22000, 500 + 4 * 3600);
        assertEquals(1, otra.size());
        assertTrue(otra.get(0).texto.contains("hubo 1 más"));
    }

    @Test
    public void banoCuentaSusTiemposEnMonotono() {
        Config c = cfg();
        c.banoSinUsoH = 1;          // aviso si 1 h sin usar el baño
        c.banoPermanenciaMin = 30;  // aviso si 30 min dentro
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        Event entra = ev("band", "zone_enter", "7", 1000);
        entra.zone = "bano";
        eng.procesar(entra, 1000, 500);
        // La pared salta +10000 s: ni la permanencia ni el "sin uso" se adelantan.
        assertTrue(eng.tick(11000, 600).isEmpty());
        // A los 30 min REALES dentro sale el aviso de permanencia.
        List<Message> perm = eng.tick(11000, 500 + 1800);
        assertEquals(1, perm.size());
        assertEquals("bano_permanencia", eng.abiertas().get(0).regla);
        // Sale del baño (cierra la permanencia) y la pared da otro salto:
        // el "sin uso" tampoco se adelanta; llega a la hora REAL.
        Event sale = ev("band", "zone_exit", "7", 11000);
        sale.zone = "bano";
        eng.procesar(sale, 11000, 500 + 1800);
        assertTrue(eng.tick(30000, 500 + 1800 + 100).isEmpty());
        List<Message> sinUso = eng.tick(30000, 500 + 3600);
        assertEquals(1, sinUso.size());
        assertEquals("bano_sin_uso", eng.abiertas().get(0).regla);
    }

    @Test
    public void retagConservaLosTiemposEnMonotono() {
        // Tras retag (llega el provisionamiento USB) los relojes de zona,
        // las ventanas puntuales y el rate limit siguen contando en tiempo
        // motor con el tag nuevo: ni se pierden ni se reinician.
        Config c = cfg();
        c.banoPermanenciaMin = 30;
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        eng.procesar(ev("escudo", "sms_bloqueado", "movil", 1000), 1000, 500);
        eng.procesar(ev("escudo", "sms_bloqueado", "movil", 1000), 1000, 500); // silenciado (1)
        Event entra = ev("band", "zone_enter", "movil", 1000);
        entra.zone = "bano";
        eng.procesar(entra, 1000, 500);
        eng.retag("movil", "7");

        // La ventana puntual sobrevive al retag (aunque la pared salte).
        assertTrue(eng.procesar(ev("escudo", "sms_bloqueado", "7", 21000), 21000, 560).isEmpty());
        // El reloj de permanencia sobrevive: avisa a los 30 min reales.
        List<Message> perm = eng.tick(11000, 500 + 1800);
        assertEquals(1, perm.size());
        assertEquals("bano_permanencia", eng.abiertas().get(0).regla);
        // Y a las 4 h reales el puntual vuelve con el recuento acumulado.
        List<Message> otra = eng.procesar(ev("escudo", "sms_bloqueado", "7", 22000), 22000, 500 + 4 * 3600);
        assertEquals(1, otra.size());
        assertTrue(otra.get(0).texto.contains("hubo 2 más"));
    }

    // ---------------- C3d (auditoría 9 dic): gaps con mono ----------------

    @Test
    public void simultaneo112CuentaLaConfirmacionEnMonotono() {
        // El perfil simultáneo 112 también corre en tiempo motor: un salto
        // de hora no adelanta el aviso conjunto familia+112.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg112(), q);
        long pared = 1000, mono = 500;
        eng.procesar(ev("sos", "pulsado", "7", pared), pared, mono);
        // Salto de pared +600: sin confirmar, NO se dispara el conjunto.
        eng.tick(pared + 600, mono + 5);
        assertFalse(vioDestinatario(q, "emergencias"));
        // A los 10 s REALES (confirmación del botón) sí: familia + 112.
        eng.tick(pared + 600, mono + 10);
        assertTrue(vioDestinatario(q, "emergencias"));
        assertTrue(vioDestinatario(q, "hija-ana"));
    }

    @Test
    public void rateLimitCuentaSusVentanasEnMonotono() {
        // Las ventanas de rate-limit (enviosGlobal/enviosClave) corren en
        // tiempo motor: un salto de hora no las reinicia.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        for (int i = 0; i < 20; i++) {
            eng.procesar(ev("band", "offline", "t" + i, 1000), 1000, 500);
        }
        assertEquals(20, q.messages.size());
        // Salto de pared +10000: la ventana global (20/h) NO se reinicia.
        assertTrue(eng.procesar(ev("band", "offline", "t20", 11000), 11000, 560).isEmpty());
        assertEquals(20, q.messages.size());
        // A la hora REAL vuelve a salir.
        assertEquals(1, eng.procesar(ev("band", "offline", "t21", 12000), 12000, 500 + 3600).size());
    }

    // ---------------- M5 (auditoría 9 dic): SOS pulsado a propósito ----------------

    @Test
    public void sosPulsadoAPropositoSaltaLaConfirmacionDePantalla() {
        // M5: si el mayor ya pulsó NECESITO AYUDA a propósito, el paso de
        // confirmación en su pantalla (30 s) no tiene sentido: se salta y
        // la familia llega en su tiempo normal (+930 s).
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event e = ev("sos", "pulsado", "7", 1000);
        e.confirmadoPorMayor = true;
        eng.procesar(e, 1000, 500);
        // A los 30 s NO sale el paso de pantalla: ya confirmó él.
        assertTrue(eng.tick(1030, 530).isEmpty());
        // La familia a los 930 s reales.
        assertTrue(eng.tick(1929, 500 + 929).isEmpty());
        List<Message> fam = eng.tick(1930, 500 + 930);
        assertEquals(1, fam.size());
        assertEquals(Arrays.asList("hija-ana", "hijo-luis"), fam.get(0).destinatarios);
    }

    @Test
    public void sosSinConfirmarMantieneElPasoDePantalla() {
        // Sin el flag (se abrió solo por la cuenta atrás) el paso de
        // confirmación en pantalla sigue existiendo a los 30 s.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("sos", "pulsado", "7", 1000), 1000, 500);
        List<Message> paso1 = eng.tick(1030, 530);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    // ---------------- Reservas del auditor sobre M5 ----------------

    @Test
    public void flagEnOtraFuenteNoSaltaLaConfirmacion() {
        // Reserva del auditor: el salto del paso 0 es SOLO para la regla
        // "sos". Si alguien quitara el "sos".equals(regla), un flag
        // confirmadoPorMayor en otra fuente saltaría su paso 0: este test
        // caza esa mutación (botón de pulsera con flag: su paso de
        // confirmación en pantalla llega a los 30 s como siempre).
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event e = ev("band", "button", "7", 1000);
        e.confirmadoPorMayor = true;
        eng.procesar(e, 1000, 500);
        List<Message> paso1 = eng.tick(1030, 530);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    @Test
    public void flagConEscaladoDeUnPasoNoExplotaNiSalta() {
        // Reserva del auditor: con un escalado de UN solo paso, el guard
        // pasos.size() > 1 evita tanto el salto como el get(1) que lanzaría
        // IndexOutOfBounds fuera de try/catch si alguien lo relajara a > 0.
        Config c = cfg();
        c.escalation.put(AlertEngine.AVISO, new ArrayList<>(Collections.singletonList(
                new AlertEngine.Step(30, Collections.singletonList(AlertEngine.ROL_CONFIRMACION_MAYOR)))));
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        Event e = ev("sos", "pulsado", "7", 1000);
        e.confirmadoPorMayor = true;
        eng.procesar(e, 1000, 500); // no lanza
        List<Message> paso1 = eng.tick(1030, 530);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    // ---------------- B (9 dic): fence del móvil ----------------

    @Test
    public void fenceExitAbreAvisoALaFamiliaConLaZona() {
        // B: FenceCore DECLARA la salida; el motor abre AVISO (familia 1+2)
        // con la zona en el texto. Interino sin flag por zona (la 011).
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event ev = ev("movil", "fence_exit", "7", 1000);
        ev.zone = "casa";
        List<Message> first = eng.procesar(ev, 1000, 500);
        assertEquals(1, first.size());
        assertEquals(AlertEngine.AVISO, first.get(0).nivel);
        assertTrue(first.get(0).texto.contains("Carmen"));
        assertTrue(first.get(0).texto.contains("ha salido de la zona casa"));
        assertEquals(1, eng.abiertas().size());
        assertEquals("fence", eng.abiertas().get(0).regla);
    }

    @Test
    public void fenceEnterResuelveElAvisoDeSalida() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        Event salida = ev("movil", "fence_exit", "7", 1000);
        salida.zone = "casa";
        eng.procesar(salida, 1000, 500);
        Event entrada = ev("movil", "fence_enter", "7", 2000);
        entrada.zone = "casa";
        List<Message> cierre = eng.procesar(entrada, 2000, 1500);
        assertEquals(1, cierre.size());
        assertTrue(cierre.get(0).texto.contains("de nuevo en una zona conocida"));
        assertTrue(eng.abiertas().isEmpty());
    }

    // ---------------- E (9 dic): teleasistencia como último escalón ----------------

    @Test
    public void teleasistenciaEsElUltimoEscalonSinCambiarLosTiemposDeFamilia() {
        // E: con número guardado, la cadena CRITICO añade un último paso con
        // teleasistencia; la familia recibe en los MISMOS instantes [medido].
        Config c = cfg();
        c.escalation.put(AlertEngine.CRITICO, TeleasistenciaCore.pasosCritico(true));
        c.recipients.put(AlertEngine.ROL_TELEASISTENCIA, Collections.singletonList("teleasistencia"));
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(c, q);
        eng.procesar(ev("band", "fall_confirmed", "7", 1000), 1000, 500);
        List<Message> m1 = eng.tick(1120, 620);   // +120 s: familia 1
        assertEquals(1, m1.size());
        assertEquals(Collections.singletonList("hija-ana"), m1.get(0).destinatarios);
        List<Message> m2 = eng.tick(1420, 920);   // +300 s: familia 1+2+3
        assertEquals(1, m2.size());
        assertEquals(3, m2.get(0).destinatarios.size());
        assertFalse(m2.get(0).destinatarios.contains("teleasistencia"));
        List<Message> m3 = eng.tick(2020, 1520);  // +600 s: entra teleasistencia
        assertEquals(1, m3.size());
        assertEquals(4, m3.get(0).destinatarios.size());
        assertTrue(m3.get(0).destinatarios.contains("teleasistencia"));
        assertTrue(m3.get(0).destinatarios.contains("hija-ana"));
        List<Message> m4 = eng.tick(2620, 2120);  // repite cada 600 s con ella
        assertEquals(1, m4.size());
        assertTrue(m4.get(0).destinatarios.contains("teleasistencia"));
    }

    // ---------------- D (9 dic): caída declarada por el acelerómetro del móvil ----------------

    @Test
    public void movilFallCandidateAbreCaidaComoCandidato() {
        // D: el FallDetectorCore del móvil DECLARA candidatos; el motor los
        // trata igual que los de la pulsera (misma regla "caida", VIGILANCIA,
        // certeza CANDIDATO) y nunca infiere nada por su cuenta.
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        List<Message> first = eng.procesar(ev("movil", "fall_candidate", "7", 1000), 1000, 500);
        assertEquals(1, first.size());
        assertEquals(AlertEngine.VIGILANCIA, first.get(0).nivel);
        assertTrue(first.get(0).texto.contains("Carmen"));
        assertEquals(1, eng.abiertas().size());
        assertEquals("caida", eng.abiertas().get(0).regla);
        assertEquals("CANDIDATO", eng.abiertas().get(0).certeza);
    }

    @Test
    public void movilFallNormalCierraBaseline() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        eng.procesar(ev("movil", "fall_candidate", "7", 1000), 1000, 500);
        eng.procesar(ev("movil", "fall_normal", "7", 1030), 1030, 530);
        assertTrue(eng.abiertas().isEmpty());
    }

    private static Event med(String type, String regla, long evidenceT) {
        Event e = ev("medicina", type, "7", evidenceT);
        e.regla = regla;
        e.label = "Pastilla de la tensión de las 09:00, sin confirmar tras 60 min";
        return e;
    }

    @Test
    public void medicinaSinConfirmarAbreAvisoALaFamiliaUnaVezPorToma() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        String regla = "medicina:r1|2026-12-13|09:00";
        List<Message> first = eng.procesar(med("sin_confirmar", regla, 1000), 1000, 500);
        assertEquals(1, first.size());
        assertEquals(AlertEngine.AVISO, first.get(0).nivel);
        assertEquals("abrir", first.get(0).accion);
        assertEquals(Collections.singletonList("hija-ana"), first.get(0).destinatarios);
        assertTrue(first.get(0).texto.contains("Carmen"));
        assertTrue(first.get(0).texto.contains("no ha confirmado su medicina"));
        assertTrue(first.get(0).texto.contains("Pastilla de la tensión"));
        // La misma toma otra vez: dedupe, ningún aviso duplicado.
        List<Message> again = eng.procesar(med("sin_confirmar", regla, 1060), 1060, 560);
        assertTrue(again.isEmpty());
        assertEquals(1, eng.abiertas().size());
        // Otra toma (otra hora) es otra alerta: confirma y escala por separado.
        eng.procesar(med("sin_confirmar", "medicina:r2|2026-12-13|21:00", 1060), 1060, 560);
        assertEquals(2, eng.abiertas().size());
    }

    @Test
    public void medicinaConfirmadaTardeCierraElAviso() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        String regla = "medicina:r1|2026-12-13|09:00";
        eng.procesar(med("sin_confirmar", regla, 1000), 1000, 500);
        List<Message> cierre = eng.procesar(med("confirmada", regla, 2000), 2000, 1500);
        assertEquals(1, cierre.size());
        assertEquals("resolver", cierre.get(0).accion);
        assertEquals(AlertEngine.INFO, cierre.get(0).nivel);
        assertTrue(cierre.get(0).texto.contains("ya confirmó su medicina"));
        assertTrue(eng.abiertas().isEmpty());
    }

    @Test
    public void medicinaCaducadaCierraPorAntiguedadNoPorMejoria() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        String regla = "medicina:r1|2026-12-13|09:00";
        eng.procesar(med("sin_confirmar", regla, 1000), 1000, 500);
        // Sin TTL genérico: pasadas 2 h la alerta sigue abierta (la cierra
        // el runner a las 6 h declarando caducada, no la falta de datos).
        eng.tick(1000 + 7200, 500 + 7200);
        assertEquals(1, eng.abiertas().size());
        List<Message> cierre = eng.procesar(med("caducada", regla, 1000 + 21600),
                1000 + 21600, 500 + 21600);
        assertEquals(1, cierre.size());
        assertEquals("expirar", cierre.get(0).accion);
        assertTrue(cierre.get(0).texto.contains("sin confirmación registrada"));
        assertTrue(eng.abiertas().isEmpty());
    }

    @Test
    public void movilTipoDesconocidoLanza() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        try {
            eng.procesar(ev("movil", "magia", "7", 1000), 1000, 500);
            fail("tipo movil desconocido debe lanzar");
        } catch (IllegalArgumentException esperada) {
            // Falla en voz alta, como el resto de fuentes.
        }
    }
}
