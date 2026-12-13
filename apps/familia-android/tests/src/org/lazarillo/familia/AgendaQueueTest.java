package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Cola offline de agenda de familia contra docs/AGENDA.md §4: sin red el
 * cambio se guarda en este móvil y se manda al volver, con la misma
 * condición; rechazada por la nube sale de pendientes con motivo y no se
 * reintenta sola; sin la 023 lo pendiente se queda. Nunca se finge guardado.
 */
public class AgendaQueueTest {

    private static AgendaCore.Event event(String title) {
        AgendaCore.Event e = new AgendaCore.Event();
        e.id = AgendaCore.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b");
        e.elderId = "demo";
        e.title = title;
        e.dateIso = "2026-12-20";
        e.timeHm = "10:00";
        return e;
    }

    private static AgendaCore.Event cloudEvent(String title, long versionAt, String updatedAt) {
        AgendaCore.Event e = event(title);
        e.versionAt = versionAt;
        e.updatedAt = updatedAt;
        return e;
    }

    @Test
    public void crearSinRedQuedaPendienteConVersionPreparada() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueSave(queue, event("Médico"), true,
                1_000L, 0L, Collections.emptyList(), "op1");
        assertEquals(AgendaQueue.EnqueueAction.QUEUED, r.action);
        assertEquals(1, queue.size());
        assertEquals(AgendaQueue.Kind.CREATE, r.op.kind);
        assertEquals(1_000L, r.op.versionAt);
        assertTrue(AgendaQueue.pendingLabel(r.op).contains("aún no está en la nube"));
        assertTrue(AgendaQueue.queuedToast(r.op.kind).contains("aún no la ve"));
    }

    @Test
    public void editarCreacionNoIntentadaSeFusiona() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.enqueueSave(queue, event("Médico"), true,
                1_000L, 0L, Collections.emptyList(), "op1");
        AgendaCore.Event edited = event("Médico de cabecera");
        edited.timeHm = "11:00";
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueSave(queue, edited, false,
                900L, 0L, Collections.emptyList(), "op2");
        assertEquals(AgendaQueue.EnqueueAction.COALESCED, r.action);
        assertEquals(1, queue.size());
        assertEquals("Médico de cabecera", queue.get(0).event.title);
        // Versión estrictamente mayor que la preparada antes, aunque el reloj atrase.
        assertEquals(1_001L, queue.get(0).versionAt);
        assertEquals(AgendaQueue.Kind.CREATE, queue.get(0).kind);
    }

    @Test
    public void editarCreacionIntentadaSeEncadenaNoSeFusiona() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.enqueueSave(queue, event("Médico"), true,
                1_000L, 0L, Collections.emptyList(), "op1");
        queue.get(0).attempted = true;
        queue.get(0).attemptedVersionAt = 1_000L;
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueSave(queue, event("Dentista"), false,
                2_000L, 0L, Collections.emptyList(), "op2");
        assertEquals(AgendaQueue.EnqueueAction.CHAINED, r.action);
        assertEquals(2, queue.size());
        assertEquals("Médico", queue.get(0).event.title);
        assertEquals(AgendaQueue.Kind.UPDATE, r.op.kind);
        assertEquals("", r.op.baseUpdatedAt);
        assertEquals(1_000L, r.op.baseVersionAt);
        assertTrue(r.op.versionAt > 1_000L);
    }

    @Test
    public void enVueloCuentaComoIntentado() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.enqueueSave(queue, event("Médico"), true,
                1_000L, 0L, Collections.emptyList(), "op1");
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueSave(queue, event("Dentista"), false,
                2_000L, 0L, Collections.singletonList("op1"), "op2");
        assertEquals(AgendaQueue.EnqueueAction.CHAINED, r.action);
        assertEquals(2, queue.size());
    }

    @Test
    public void cambiarConservaCondicionYSuperaNubePendienteYRefusal() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaCore.Event cloud = cloudEvent("Médico", 5_000L, "2026-12-13T10:00:00+01:00");
        // knownVersionAt = refusal más nuevo que la fila de la nube.
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueSave(queue, cloud, false,
                4_000L, 6_000L, Collections.emptyList(), "op1");
        assertEquals(AgendaQueue.Kind.UPDATE, r.op.kind);
        assertEquals("2026-12-13T10:00:00+01:00", r.op.baseUpdatedAt);
        assertEquals(6_001L, r.op.versionAt);
        // Reeditar sin haber intentado: misma condición, versión mayor.
        AgendaQueue.EnqueueResult r2 = AgendaQueue.enqueueSave(queue,
                cloudEvent("Dentista", 5_000L, "2026-12-13T10:00:00+01:00"), false,
                4_500L, 6_000L, Collections.emptyList(), "op2");
        assertEquals(AgendaQueue.EnqueueAction.COALESCED, r2.action);
        assertEquals(1, queue.size());
        assertEquals("2026-12-13T10:00:00+01:00", r2.op.baseUpdatedAt);
        assertEquals(6_002L, r2.op.versionAt);
    }

    @Test
    public void borrarCreacionNuncaIntentadaLaDescarta() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.enqueueSave(queue, event("Médico"), true,
                1_000L, 0L, Collections.emptyList(), "op1");
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueDelete(queue, event("Médico"),
                2_000L, 0L, Collections.emptyList(), "op2");
        assertEquals(AgendaQueue.EnqueueAction.DROPPED_CREATE, r.action);
        assertTrue(queue.isEmpty());
    }

    @Test
    public void borrarTrasCreacionIntentadaSeEncadena() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.enqueueSave(queue, event("Médico"), true,
                1_000L, 0L, Collections.emptyList(), "op1");
        queue.get(0).attempted = true;
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueDelete(queue, event("Médico"),
                2_000L, 0L, Collections.emptyList(), "op2");
        assertEquals(AgendaQueue.EnqueueAction.CHAINED, r.action);
        assertEquals(2, queue.size());
        assertEquals(AgendaQueue.Kind.DELETE, r.op.kind);
        assertEquals(1_000L, r.op.baseVersionAt);
    }

    @Test
    public void borrarSustituyeCambioNoIntentadoConSuCondicion() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaCore.Event cloud = cloudEvent("Médico", 5_000L, "2026-12-13T10:00:00+01:00");
        AgendaQueue.enqueueSave(queue, cloud, false,
                6_000L, 5_000L, Collections.emptyList(), "op1");
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueDelete(queue, cloud,
                7_000L, 5_000L, Collections.emptyList(), "op2");
        assertEquals(AgendaQueue.EnqueueAction.COALESCED, r.action);
        assertEquals(1, queue.size());
        assertEquals(AgendaQueue.Kind.DELETE, r.op.kind);
        assertEquals("2026-12-13T10:00:00+01:00", r.op.baseUpdatedAt);
        assertTrue(r.op.versionAt > 6_000L);
        // Borrar otra vez no duplica el borrado pendiente.
        AgendaQueue.EnqueueResult again = AgendaQueue.enqueueDelete(queue, cloud,
                8_000L, 5_000L, Collections.emptyList(), "op3");
        assertEquals(AgendaQueue.EnqueueAction.ALREADY_DELETING, again.action);
        assertEquals(1, queue.size());
    }

    @Test
    public void colaLlenaNoEncolaNiFinge() {
        List<AgendaQueue.Op> queue = new ArrayList<>();
        for (int i = 0; i < AgendaQueue.MAX_PENDING; i++) {
            AgendaQueue.Op op = new AgendaQueue.Op();
            op.opId = "op" + i;
            op.event = event("Médico");
            op.event.id = AgendaCore.newId("demo");
            queue.add(op);
        }
        AgendaQueue.EnqueueResult r = AgendaQueue.enqueueSave(queue, event("Nueva"), true,
                1_000L, 0L, Collections.emptyList(), "opX");
        assertEquals(AgendaQueue.EnqueueAction.FULL, r.action);
        assertEquals(AgendaQueue.MAX_PENDING, queue.size());
    }

    @Test
    public void clasificacionDeRespuestas() {
        assertEquals(AgendaQueue.Verdict.KEEP_OFFLINE, AgendaQueue.classify(0, ""));
        assertEquals(AgendaQueue.Verdict.DONE, AgendaQueue.classify(201, "[]"));
        // Sin la 023: lo pendiente se queda para cuando esté (§4).
        assertEquals(AgendaQueue.Verdict.KEEP_UNAVAILABLE,
                AgendaQueue.classify(404, "{\"code\":\"PGRST205\"}"));
        // Rechazos definitivos: salen de pendientes con aviso.
        assertEquals(AgendaQueue.Verdict.REJECTED,
                AgendaQueue.classify(400, "{\"code\":\"54000\"}"));
        assertEquals(AgendaQueue.Verdict.REJECTED,
                AgendaQueue.classify(403, "{\"code\":\"42501\"}"));
        assertEquals(AgendaQueue.Verdict.REJECTED,
                AgendaQueue.classify(400, "{\"code\":\"22023\"}"));
        assertEquals(AgendaQueue.Verdict.REJECTED,
                AgendaQueue.classify(409, "{\"code\":\"23514\"}"));
        // Pasajeros: se quedan sin tirar el cambio.
        assertEquals(AgendaQueue.Verdict.KEEP_RETRY, AgendaQueue.classify(500, ""));
        assertEquals(AgendaQueue.Verdict.KEEP_RETRY, AgendaQueue.classify(429, ""));
        assertEquals(AgendaQueue.Verdict.KEEP_RETRY, AgendaQueue.classify(401, ""));
    }

    @Test
    public void motivosDeRechazoEnLlano() {
        assertTrue(AgendaQueue.rejectionMessage("54000", 400, "")
                .contains("su agenda está llena (300 cosas)"));
        assertTrue(AgendaQueue.rejectionMessage("42501", 403, "")
                .contains("solo un admin"));
        assertTrue(AgendaQueue.rejectionMessage("22023", 400, "")
                .contains("hora de este móvil"));
        assertTrue(AgendaQueue.conflictMessage(AgendaQueue.Kind.UPDATE)
                .contains("no se ha pisado"));
        assertTrue(AgendaQueue.conflictMessage(AgendaQueue.Kind.DELETE)
                .contains("no se ha borrado"));
    }

    @Test
    public void opIlegibleNoSeManda() {
        AgendaQueue.Op op = new AgendaQueue.Op();
        op.opId = "op1";
        op.kind = AgendaQueue.Kind.CREATE;
        op.event = event("Médico");
        op.versionAt = 1_000L;
        assertTrue(AgendaQueue.opLooksValid(op));
        op.event.title = "Mira timo.com";
        assertFalse(AgendaQueue.opLooksValid(op));
        op.event = event("Médico");
        op.event.elderId = "otro";
        assertFalse("id de otro mayor", AgendaQueue.opLooksValid(op));
        op.event = event("Médico");
        op.versionAt = 0;
        assertFalse(AgendaQueue.opLooksValid(op));
    }
}
