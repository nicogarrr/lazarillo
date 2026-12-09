package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.lazarillo.os.alerts.AlertEngine;
import org.lazarillo.os.alerts.AlertEngine.Alert;
import org.lazarillo.os.alerts.AlertEngine.Config;
import org.lazarillo.os.alerts.AlertEngine.Event;
import org.lazarillo.os.alerts.AlertEngine.Message;
import org.lazarillo.os.alerts.AlertEngine.SimulatedQueue;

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

        // Y el escalado SIGUE desde donde iba: al llegar el siguiente paso
        // (30 s para AVISO: confirmación en la pantalla del mayor), el motor
        // restaurado emite el mensaje. El assert mata el mutante que no
        // restaura escPaso/proxEscT: sin ellos no sale ningún mensaje.
        // (msgsAntes se conserva solo como referencia del estado previo.)
        assertTrue("antes del reinicio ya salió el aviso de apertura", msgsAntes > 0);
        Message esc = null;
        for (long t = t0 + 1; t <= t0 + 1200 && esc == null; t++) {
            for (Message m : e2.tick(t)) {
                if ("escalar".equals(m.accion)) esc = m;
            }
        }
        assertTrue("el motor restaurado sigue escalando tras el reinicio", esc != null);
        assertEquals(Collections.singletonList("pantalla-mayor"), esc.destinatarios);

        // Y la reanudación alcanza a la familia (segundo paso del AVISO):
        // es lo que prueba el probe P1 del auditor; el test también.
        Message familia = null;
        for (long t = t0 + 31; t <= t0 + 2000 && familia == null; t++) {
            for (Message m : e2.tick(t)) {
                if ("escalar".equals(m.accion) && m.destinatarios.contains("familia-1")) {
                    familia = m;
                }
            }
        }
        assertTrue("el escalado reanudado alcanza a la familia", familia != null);
    }

    @Test
    public void relojAtrasTrasReinicioNoMataElMotor() {
        // C3b (auditor): tras un reinicio el reloj de pared puede ir por
        // DETRÁS del estado persistido (ajuste NTP, hora manual). Antes el
        // motor lanzaba en cada tick y el catch del servicio se lo tragaba:
        // motor muerto en silencio. Ahora el retroceso se clampa.
        SimulatedQueue out1 = new SimulatedQueue();
        AlertEngine e1 = new AlertEngine(cfg(), out1);
        long t0 = 3_000_000L;
        e1.procesar(sos("carmen-a1b2c3", t0), t0);
        String estado = e1.exportState();

        SimulatedQueue out2 = new SimulatedQueue();
        AlertEngine e2 = new AlertEngine(cfg(), out2);
        e2.importState(estado);

        // El móvil arranca con la hora 10 minutos por detrás: ni tick ni
        // procesar lanzan; el motor no retrocede, solo espera.
        e2.tick(t0 - 600);
        e2.procesar(sos("carmen-a1b2c3", t0 - 600), t0 - 600);
        assertEquals(1, e2.abiertas().size());
        assertEquals(0, out2.messages.size());

        // Cuando la hora alcanza el siguiente paso del escalado, sale.
        boolean escalado = false;
        for (long t = t0 - 599; t <= t0 + 60 && !escalado; t++) {
            for (Message m : e2.tick(t)) {
                if ("escalar".equals(m.accion)) escalado = true;
            }
        }
        assertTrue("el motor sigue escalando cuando la hora se recupera", escalado);
    }

    @Test
    public void retagTrasCambioDeIdentidadSinDuplicados() {
        // C3b (auditor): las alertas restauradas con el tag viejo ("movil",
        // antes del provisionamiento) no deduplicaban con los eventos del
        // tag nuevo y nadie las cerraba. retag las mueve al tag nuevo.
        SimulatedQueue out = new SimulatedQueue();
        AlertEngine e = new AlertEngine(cfg(), out);
        long t0 = 4_000_000L;
        e.procesar(sos("movil", t0), t0);
        assertEquals(1, e.abiertas().size());

        e.retag("movil", "carmen-a1b2c3");
        assertEquals("carmen-a1b2c3", e.abiertas().get(0).tag);

        // El mismo SOS con la identidad nueva deduplica: no abre otro.
        e.procesar(sos("carmen-a1b2c3", t0 + 5), t0 + 5);
        assertEquals(1, e.abiertas().size());

        // Y el cierre con el tag nuevo la cierra de verdad.
        Event cierre = new Event();
        cierre.source = "sos";
        cierre.type = "cancelado";
        cierre.tag = "carmen-a1b2c3";
        cierre.evidenceT = t0 + 10;
        e.procesar(cierre, t0 + 10);
        assertEquals(0, e.abiertas().size());
    }

    @Test
    public void retagConDestinoYaAbiertoConservaUnaSola() {
        SimulatedQueue out = new SimulatedQueue();
        AlertEngine e = new AlertEngine(cfg(), out);
        long t0 = 5_000_000L;
        e.procesar(sos("movil", t0), t0);
        e.procesar(sos("carmen-a1b2c3", t0 + 5), t0 + 5);
        assertEquals(2, e.abiertas().size());
        e.retag("movil", "carmen-a1b2c3");
        assertEquals("el duplicado se funde en una sola alerta", 1, e.abiertas().size());
        assertEquals("se conserva la más antigua", t0, e.abiertas().get(0).openedT);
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

    // ------------- C3c (auditoría 9 dic): ancla monótona persistida -------------

    @Test
    public void anclaMonotonaPersistidaSigueElEscaladoEnElMismoArranque() {
        // Mismo arranque (elapsedRealtime continúa): el motor restaurado
        // sigue el escalado en el instante exacto, sin saltos de pared.
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300);
        String estado = e1.exportState();

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(estado);
        // 30 s reales después (mono continúa) aunque la pared salte +5000.
        assertTrue(e2.tick(pared + 5000, 329).isEmpty());
        List<Message> paso1 = e2.tick(pared + 5000, 330);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    @Test
    public void anclaMonotonaPersistidaSobreviveAlReinicioSinRafaga() {
        // Tras reiniciar, elapsedRealtime vuelve a 0: el tiempo apagado NO
        // cuenta (lado seguro) y el escalado continúa sin disparar ráfagas.
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300);
        e1.tick(pared + 10, 310);   // 10 s reales de SOS antes de apagar
        String estado = e1.exportState();

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(estado);
        // Nuevo arranque: mono reiniciado y la pared 20 min más tarde.
        assertTrue("sin ráfaga de escalado tras el reinicio",
                e2.tick(pared + 1200, 5).isEmpty());
        // El paso 1 (30 s) sale cuando se cumplen 30 s reales CONTADOS:
        // 10 antes de apagar + 20 ahora.
        assertTrue(e2.tick(pared + 1200, 24).isEmpty());
        List<Message> paso1 = e2.tick(pared + 1200, 25);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    @Test
    public void estadoDeVersionAnteriorSinAnclaReiniciaPlazosSeguro() {
        // Un estado exportado por C3b o anterior no trae líneas de ancla ni
        // campos motor en las alertas. Al restaurarlo, los plazos siguen en
        // la base del reloj persistido: ni un salto de pared dispara el
        // escalado ni el TTL caduca nada antes de tiempo.
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300);
        String estado = e1.exportState();

        // Reconstruye el formato antiguo: sin ancla y alertas de 23 campos.
        StringBuilder viejo = new StringBuilder();
        for (String linea : estado.split("\n")) {
            if (linea.startsWith("motor\t") || linea.startsWith("monoancla\t")
                    || linea.startsWith("motorancla\t")) continue;
            if (linea.startsWith("alert\t")) {
                String[] f = linea.split("\t", -1);
                StringBuilder l = new StringBuilder();
                for (int i = 0; i < 23; i++) {
                    if (i > 0) l.append('\t');
                    l.append(f[i]);
                }
                linea = l.toString();
            }
            viejo.append(linea).append('\n');
        }

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(viejo.toString());
        assertEquals(1, e2.abiertas().size());
        // Salto de pared de +20000 s (> TTL): ni caduca ni escala.
        assertTrue(e2.tick(pared + 20000, 5).isEmpty());
        assertEquals(1, e2.abiertas().size());
        // El escalado continúa en su base original: paso 1 a los 30 s del
        // reloj persistido.
        assertTrue(e2.tick(pared + 20000, 34).isEmpty());
        List<Message> paso1 = e2.tick(pared + 20000, 35);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    @Test
    public void marcasMotorDeLasAlertasSobrevivenAlExportImport() {
        // Los campos motor de cada alerta (apertura/ultimo/critico) van en
        // el estado: tras restaurar, el TTL no reinicia de golpe ni el
        // escalado pierde su sitio.
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300);
        e1.tick(pared + 10, 310);
        Alert antes = e1.abiertas().get(0);
        String estado = e1.exportState();

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(estado);
        Alert r = e2.abiertas().get(0);
        assertEquals(antes.aperturaMotor, r.aperturaMotor);
        assertEquals(antes.ultimoMotor, r.ultimoMotor);
        assertEquals(antes.criticoMotor, r.criticoMotor);
        assertEquals(antes.proxEscT, r.proxEscT);
        assertEquals(antes.pendiente, r.pendiente);
    }

    // ------------- C3d (auditoría 9 dic): id de arranque -------------

    @Test
    public void bootDistintoConUptimeMayorNoSeConfundeConElMismoArranque() {
        // C3d (auditor, medido): tras un reinicio cuyo uptime YA supera al
        // de la ancla guardada (dos reinicios seguidos o arranque tardío
        // del servicio), sin id de arranque parecía el MISMO arranque: el
        // tiempo motor saltaba y un SOS vivo podía caducar o escalar de
        // golpe.
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300, 7);   // boot 7
        String estado = e1.exportState();

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(estado);
        // Nuevo arranque (boot 8) con uptime 400 (> 300 de la ancla) y la
        // pared 3 h más tarde: sin boot el motor saltaría 100 s de golpe.
        assertTrue(e2.tick(pared + 10800, 400, 8).isEmpty());
        assertEquals(1, e2.abiertas().size());
        // El escalado sigue desde lo persistido: paso 1 a los 30 s contados.
        List<Message> paso1 = e2.tick(pared + 10800, 430, 8);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    @Test
    public void bootDesconocidoCaeAlRespaldoDelMonotono() {
        // Sin BOOT_COUNT (-1) manda la comparación del monótono (C3c).
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300, -1);
        String estado = e1.exportState();

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(estado);
        // Mono reiniciado (retrocede): se detecta reinicio sin boot.
        assertTrue(e2.tick(pared + 1200, 5, -1).isEmpty());
        assertTrue(e2.tick(pared + 1200, 34, -1).isEmpty());
        List<Message> paso1 = e2.tick(pared + 1200, 35, -1);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }

    @Test
    public void bootGuardadoYLuegoDesconocidoNoCongelaElMotor() {
        // Reserva del auditor: con un boot guardado, un caller SIN
        // BOOT_COUNT (-1) no debe interpretarse como reinicio: el motor
        // sigue avanzando por el monótono.
        AlertEngine e1 = new AlertEngine(cfg(), new SimulatedQueue());
        long pared = 1_000_000L;
        e1.procesar(sos("carmen-a1b2c3", pared), pared, 300, 7);
        String estado = e1.exportState();

        AlertEngine e2 = new AlertEngine(cfg(), new SimulatedQueue());
        e2.importState(estado);
        // Mismo arranque (el mono continúa) pero el caller no sabe el boot:
        // NO se reancla; el escalado llega a su hora exacta.
        assertTrue(e2.tick(pared + 10, 329, -1).isEmpty());
        List<Message> paso1 = e2.tick(pared + 10, 330, -1);
        assertEquals(1, paso1.size());
        assertEquals(Collections.singletonList("pantalla-mayor"), paso1.get(0).destinatarios);
    }
}
