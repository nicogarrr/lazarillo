package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.Test;

import org.lazarillo.os.alerts.AlertEngine;
import org.lazarillo.os.alerts.AlertEngine.Config;
import org.lazarillo.os.alerts.AlertEngine.Event;
import org.lazarillo.os.alerts.AlertEngine.Message;
import org.lazarillo.os.alerts.AlertEngine.SimulatedQueue;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Escudo anti-estafa (9-dic-2026): los bloqueos del propio móvil (SMS con
 * enlace de desconocido, llamada rechazada, app en llamada) llegan al
 * AlertEngine como VIGILANCIA para familia-1, con certeza NOT_INFERRED (el
 * móvil no decide qué es estafa) y texto accionable. Sin red, reloj
 * inyectado.
 */
public class ScamShieldTest {

    private static Config cfg() {
        Config c = new Config();
        Map<String, List<String>> rec = new HashMap<>();
        rec.put(AlertEngine.ROL_CONFIRMACION_MAYOR, Collections.singletonList("pantalla-mayor"));
        rec.put(AlertEngine.ROL_FAMILIA_1, Collections.singletonList("hija-ana"));
        rec.put(AlertEngine.ROL_FAMILIA_2, Collections.singletonList("hijo-luis"));
        rec.put(AlertEngine.ROL_FAMILIA_3, Collections.singletonList("vecina-maria"));
        c.recipients = rec;
        c.personas.put("7", "Carmen");
        return c;
    }

    @Test
    public void bloquearAperturaSoloExternasYSoloEnLlamada() {
        assertTrue(ScamShieldCore.bloquearApertura(true, false));   // llamada + app externa: bloquea
        assertFalse(ScamShieldCore.bloquearApertura(true, true));   // pantalla interna del kiosk: pasa
        assertFalse(ScamShieldCore.bloquearApertura(false, false)); // sin llamada: pasa
        assertFalse(ScamShieldCore.bloquearApertura(false, true));
    }

    @Test
    public void smsBloqueadoAvisaAFamilia1() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        List<Message> out = eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_SMS, "7", 1000), 1000);
        assertEquals(1, out.size());
        Message m = out.get(0);
        assertEquals(AlertEngine.VIGILANCIA, m.nivel);
        assertEquals("abrir", m.accion);
        assertEquals(Collections.singletonList("hija-ana"), m.destinatarios);
        assertEquals("NOT_INFERRED", m.fall); // el móvil NO infiere estafas
        assertTrue(m.texto.contains("SMS"));
        assertTrue(m.texto.contains("Carmen"));
        assertTrue(m.texto.contains("SIMULADO")); // marca mientras el canal no esté autorizado
    }

    @Test
    public void llamadaRechazadaYAppEnLlamadaTambienAvisan() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        List<Message> a = eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_LLAMADA, "7", 1000), 1000);
        assertEquals(1, a.size());
        assertTrue(a.get(0).texto.contains("llamada"));
        List<Message> b = eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_APP, "7", 1000), 1000);
        assertEquals(1, b.size());
        assertTrue(b.get(0).texto.contains("app"));
        assertTrue(b.get(0).texto.contains("estafa"));
    }

    @Test
    public void escudoEsPuntualVentanaAntiTormentaNoDedupeEterno() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        // Primer bloqueo: avisa en el momento.
        assertEquals(1, eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_LLAMADA, "7", 1000), 1000).size());
        // Repeticiones dentro de la ventana (4 h por defecto): callan, no spamean.
        assertEquals(0, eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_LLAMADA, "7", 1001), 1001).size());
        assertEquals(0, eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_LLAMADA, "7", 1000 + 3600), 1000 + 3600).size());
        assertEquals(1, q.messages.size());
        // NO queda alerta abierta: no depende de tick() ni dedupea para siempre.
        assertTrue(eng.abiertas().isEmpty());
        // Otro tipo de bloqueo tiene su propia ventana.
        assertEquals(1, eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_SMS, "7", 4601), 4601).size());
        // Pasada la ventana, el siguiente bloqueo VUELVE a avisar (señal de
        // estafa en curso que la familia debe ver) y trae el RECUENTO de los
        // silenciados (D1b: la familia ve "y 2 más", no un silencio ciego).
        long despues = 1000 + 4 * 3600 + 1;
        assertEquals(1, eng.procesar(ScamShieldCore.evento(ScamShieldCore.T_LLAMADA, "7", despues), despues).size());
        assertEquals(3, q.messages.size());
        assertTrue(q.messages.get(2).texto.contains("hubo 2 más"));
    }

    @Test
    public void tiposDesconocidosYEventosSinTagFallanEnVozAlta() {
        SimulatedQueue q = new SimulatedQueue();
        AlertEngine eng = new AlertEngine(cfg(), q);
        try {
            eng.procesar(ScamShieldCore.evento("inventado", "7", 1000), 1000);
            fail("tipo escudo desconocido debe lanzar");
        } catch (IllegalArgumentException expected) {
        }
        Event sinTag = ScamShieldCore.evento(ScamShieldCore.T_SMS, "", 1000);
        try {
            eng.procesar(sinTag, 1000);
            fail("evento sin tag debe lanzar");
        } catch (IllegalArgumentException expected) {
        }
        assertEquals(0, q.messages.size());
    }
}
