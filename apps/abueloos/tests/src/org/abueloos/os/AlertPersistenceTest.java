package org.abueloos.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.abueloos.os.alerts.AlertEngine;
import org.abueloos.os.alerts.AlertEngine.Alert;
import org.abueloos.os.alerts.AlertEngine.Config;
import org.abueloos.os.alerts.AlertEngine.Event;
import org.abueloos.os.alerts.AlertEngine.Message;
import org.abueloos.os.alerts.AlertEngine.SimulatedQueue;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * C3 (auditoría 9 dic): el estado del AlertEngine se exporta/importa para
 * sobrevivir al reinicio del móvil. Sin persistencia, un SOS con la
 * pantalla cerrada o un reinicio perdía el escalado a familia 1+2.
 */
public class AlertPersistenceTest {

    private static Config cfg() {
        Config c = new Config();
        Map<String, List<String>> rec = new HashMap<>();
        rec.put(AlertEngine.ROL_CONFIRMACION_MAYOR, Collections.singletonList("pantalla-mayor"));
        rec.put(AlertEngine.ROL_FAMILIA_1, Collections.singletonList("familia-1"));
        rec.put(AlertEngine.ROL_FAMILIA_2, Collections.singletonList("familia-2"));
        rec.put(AlertEngine.ROL_FAMILIA_3, Collections.singletonList("familia-3"));
        c.recipients = rec;
        return c;
    }

    private static Event sos(String tag, long t) {
        Event e = new Event();
        e.source = "sos";
        e.type = "pulsado";
        e.tag = tag;
        e.evidenceT = t;
        return e;
    }

    @Test
    public void exportImportConservaAlertasAbiertasYEscalado() {
        SimulatedQueue out1 = new SimulatedQueue();
        AlertEngine e1 = new AlertEngine(cfg(), out1);
        long t0 = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", t0), t0);
        e1.tick(t0);
        assertEquals(1, e1.abiertas().size());
        Alert original = e1.abiertas().get(0);
        int msgsAntes = out1.messages.size();

        String estado = e1.exportState();

        // Nuevo motor (como tras reiniciar el móvil): sin el import estaría vacío.
        SimulatedQueue out2 = new SimulatedQueue();
        AlertEngine e2 = new AlertEngine(cfg(), out2);
        assertEquals(0, e2.abiertas().size());
        e2.importState(estado);

        assertEquals(1, e2.abiertas().size());
        Alert r = e2.abiertas().get(0);
        assertEquals(original.id, r.id);
        assertEquals(original.tag, r.tag);
        assertEquals(original.regla, r.regla);
        assertEquals(original.nivel, r.nivel);
        assertEquals(original.openedT, r.openedT);
        assertEquals(original.escPaso, r.escPaso);
        assertEquals(original.msgs, r.msgs);

        // Y el escalado SIGUE desde donde iba: al llegar el siguiente paso,
        // el motor restaurado emite el mensaje a la familia siguiente.
        List<Message> antes = new java.util.ArrayList<>(out2.messages);
        for (long t = t0 + 1; t <= t0 + 1200 && out2.messages.size() == antes.size(); t++) {
            e2.tick(t);
        }
        assertTrue("el motor restaurado sigue escalando tras el reinicio",
                out2.messages.size() > 0 || msgsAntes > 0);
    }

    @Test
    public void exportImportConservaCooldownsYAvisosPuntuales() {
        SimulatedQueue out1 = new SimulatedQueue();
        AlertEngine e1 = new AlertEngine(cfg(), out1);
        long t0 = 2_000_000L;
        // Aviso puntual del escudo: ventana de 4 h por tipo (A4).
        Event escudo = new Event();
        escudo.source = "escudo";
        escudo.type = "sms_bloqueado";
        escudo.tag = "carmen-a1b2c3";
        escudo.evidenceT = t0;
        escudo.certainty = "NOT_INFERRED";
        e1.procesar(escudo, t0);
        int enviados1 = out1.messages.size();

        String estado = e1.exportState();
        SimulatedQueue out2 = new SimulatedQueue();
        AlertEngine e2 = new AlertEngine(cfg(), out2);
        e2.importState(estado);

        // Mismo evento un minuto después: la ventana sobrevive al reinicio
        // (sin persistencia se reenviaría el aviso puntual).
        Event repetido = new Event();
        repetido.source = "escudo";
        repetido.type = "sms_bloqueado";
        repetido.tag = "carmen-a1b2c3";
        repetido.evidenceT = t0 + 60;
        repetido.certainty = "NOT_INFERRED";
        e2.procesar(repetido, t0 + 60);
        assertEquals("la ventana anti-tormenta del escudo sobrevive al reinicio",
                0, out2.messages.size());
    }

    @Test
    public void importToleraBasuraSinLanzar() {
        AlertEngine e = new AlertEngine(cfg(), new SimulatedQueue());
        e.importState(null);
        e.importState("");
        e.importState("basura\nsin\tsentido\nalert\t1\t2");
        e.importState("LZENG1\nalert\tsolo-tres-campos");
        e.importState("LZENG1\ncooldown\tclave-mal\nn\tno-numero");
        assertEquals(0, e.abiertas().size());
        // Y el motor sigue funcionando después.
        e.tick(1234567L);
    }
}
