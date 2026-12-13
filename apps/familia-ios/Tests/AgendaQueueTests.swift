import Foundation
import XCTest
@testable import LazarilloOSFamilia

/// Cola offline de agenda de familia contra docs/AGENDA.md §4: sin red
/// el cambio se guarda en este iPhone y se manda al volver, con la
/// misma condición; rechazada por la nube sale de pendientes con
/// motivo y no se reintenta sola; sin la 023 lo pendiente se queda.
/// Nunca se finge guardado. Espejo de AgendaQueueTest (Android): los
/// mismos vectores deben dar lo mismo en las dos apps.
final class AgendaQueueTests: XCTestCase {

    private func event(_ title: String) -> AgendaCore.Event {
        var e = AgendaCore.Event()
        e.id = AgendaCore.bindId(
            elderId: "demo",
            seedUuid: "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b") ?? ""
        e.elderId = "demo"
        e.title = title
        e.dateIso = "2026-12-20"
        e.timeHm = "10:00"
        return e
    }

    private func cloudEvent(_ title: String, versionAt: Int64,
                            updatedAt: String) -> AgendaCore.Event {
        var e = event(title)
        e.versionAt = versionAt
        e.updatedAt = updatedAt
        return e
    }

    func testCrearSinRedQuedaPendienteConVersionPreparada() {
        var queue: [AgendaQueue.Op] = []
        let r = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Médico"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op1")
        XCTAssertEqual(r.action, .queued)
        XCTAssertEqual(queue.count, 1)
        XCTAssertEqual(r.op?.kind, .create)
        XCTAssertEqual(r.op?.versionAt, 1_000)
        XCTAssertTrue(r.op.map {
            AgendaQueue.pendingLabel($0).contains("aún no está en la nube")
        } ?? false)
        XCTAssertTrue(AgendaQueue.queuedToast(.create)
            .contains("aún no la ve"))
    }

    func testEditarCreacionNoIntentadaSeFusiona() {
        var queue: [AgendaQueue.Op] = []
        _ = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Médico"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op1")
        var edited = event("Médico de cabecera")
        edited.timeHm = "11:00"
        let r = AgendaQueue.enqueueSave(
            queue: &queue, draft: edited, isNew: false,
            nowMs: 900, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op2")
        XCTAssertEqual(r.action, .coalesced)
        XCTAssertEqual(queue.count, 1)
        XCTAssertEqual(queue[0].event.title, "Médico de cabecera")
        // Versión mayor que la preparada antes, aunque el reloj atrase.
        XCTAssertEqual(queue[0].versionAt, 1_001)
        XCTAssertEqual(queue[0].kind, .create)
    }

    func testEditarCreacionIntentadaSeEncadenaNoSeFusiona() {
        var queue: [AgendaQueue.Op] = []
        _ = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Médico"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op1")
        queue[0].attempted = true
        queue[0].attemptedVersionAt = 1_000
        let r = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Dentista"), isNew: false,
            nowMs: 2_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op2")
        XCTAssertEqual(r.action, .chained)
        XCTAssertEqual(queue.count, 2)
        XCTAssertEqual(queue[0].event.title, "Médico")
        XCTAssertEqual(r.op?.kind, .update)
        XCTAssertEqual(r.op?.baseUpdatedAt, "")
        XCTAssertEqual(r.op?.baseVersionAt, 1_000)
        XCTAssertTrue((r.op?.versionAt ?? 0) > 1_000)
    }

    func testEnVueloCuentaComoIntentado() {
        var queue: [AgendaQueue.Op] = []
        _ = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Médico"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op1")
        let r = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Dentista"), isNew: false,
            nowMs: 2_000, knownVersionAt: 0, inFlightOpIds: ["op1"],
            newOpId: "op2")
        XCTAssertEqual(r.action, .chained)
        XCTAssertEqual(queue.count, 2)
    }

    func testCambiarConservaCondicionYSuperaNubePendienteYRefusal() {
        var queue: [AgendaQueue.Op] = []
        let cloud = cloudEvent("Médico", versionAt: 5_000,
                               updatedAt: "2026-12-13T10:00:00+01:00")
        // knownVersionAt = refusal más nuevo que la fila de la nube.
        let r = AgendaQueue.enqueueSave(
            queue: &queue, draft: cloud, isNew: false,
            nowMs: 4_000, knownVersionAt: 6_000, inFlightOpIds: [],
            newOpId: "op1")
        XCTAssertEqual(r.op?.kind, .update)
        XCTAssertEqual(r.op?.baseUpdatedAt, "2026-12-13T10:00:00+01:00")
        XCTAssertEqual(r.op?.versionAt, 6_001)
        // Reeditar sin haber intentado: misma condición, versión mayor.
        let r2 = AgendaQueue.enqueueSave(
            queue: &queue,
            draft: cloudEvent("Dentista", versionAt: 5_000,
                              updatedAt: "2026-12-13T10:00:00+01:00"),
            isNew: false, nowMs: 4_500, knownVersionAt: 6_000,
            inFlightOpIds: [], newOpId: "op2")
        XCTAssertEqual(r2.action, .coalesced)
        XCTAssertEqual(queue.count, 1)
        XCTAssertEqual(r2.op?.baseUpdatedAt, "2026-12-13T10:00:00+01:00")
        XCTAssertEqual(r2.op?.versionAt, 6_002)
    }

    func testBorrarCreacionNuncaIntentadaLaDescarta() {
        var queue: [AgendaQueue.Op] = []
        _ = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Médico"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op1")
        let r = AgendaQueue.enqueueDelete(
            queue: &queue, event: event("Médico"), nowMs: 2_000,
            knownVersionAt: 0, inFlightOpIds: [], newOpId: "op2")
        XCTAssertEqual(r.action, .droppedCreate)
        XCTAssertTrue(queue.isEmpty)
    }

    func testBorrarTrasCreacionIntentadaSeEncadena() {
        var queue: [AgendaQueue.Op] = []
        _ = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Médico"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "op1")
        queue[0].attempted = true
        let r = AgendaQueue.enqueueDelete(
            queue: &queue, event: event("Médico"), nowMs: 2_000,
            knownVersionAt: 0, inFlightOpIds: [], newOpId: "op2")
        XCTAssertEqual(r.action, .chained)
        XCTAssertEqual(queue.count, 2)
        XCTAssertEqual(r.op?.kind, .delete)
        XCTAssertEqual(r.op?.baseVersionAt, 1_000)
    }

    func testBorrarSustituyeCambioNoIntentadoConSuCondicion() {
        var queue: [AgendaQueue.Op] = []
        let cloud = cloudEvent("Médico", versionAt: 5_000,
                               updatedAt: "2026-12-13T10:00:00+01:00")
        _ = AgendaQueue.enqueueSave(
            queue: &queue, draft: cloud, isNew: false,
            nowMs: 6_000, knownVersionAt: 5_000, inFlightOpIds: [],
            newOpId: "op1")
        let r = AgendaQueue.enqueueDelete(
            queue: &queue, event: cloud, nowMs: 7_000,
            knownVersionAt: 5_000, inFlightOpIds: [], newOpId: "op2")
        XCTAssertEqual(r.action, .coalesced)
        XCTAssertEqual(queue.count, 1)
        XCTAssertEqual(r.op?.kind, .delete)
        XCTAssertEqual(r.op?.baseUpdatedAt, "2026-12-13T10:00:00+01:00")
        XCTAssertTrue((r.op?.versionAt ?? 0) > 6_000)
        // Borrar otra vez no duplica el borrado pendiente.
        let again = AgendaQueue.enqueueDelete(
            queue: &queue, event: cloud, nowMs: 8_000,
            knownVersionAt: 5_000, inFlightOpIds: [], newOpId: "op3")
        XCTAssertEqual(again.action, .alreadyDeleting)
        XCTAssertEqual(queue.count, 1)
    }

    func testColaLlenaNoEncolaNiFinge() {
        var queue: [AgendaQueue.Op] = []
        for i in 0..<AgendaQueue.maxPending {
            var op = AgendaQueue.Op()
            op.opId = "op\(i)"
            op.event = event("Médico")
            op.event.id = AgendaCore.newId(elderId: "demo")
            queue.append(op)
        }
        let r = AgendaQueue.enqueueSave(
            queue: &queue, draft: event("Nueva"), isNew: true,
            nowMs: 1_000, knownVersionAt: 0, inFlightOpIds: [],
            newOpId: "opX")
        XCTAssertEqual(r.action, .full)
        XCTAssertEqual(queue.count, AgendaQueue.maxPending)
    }

    func testClasificacionDeRespuestas() {
        XCTAssertEqual(AgendaQueue.classify(status: 0, body: ""),
                       .keepOffline)
        XCTAssertEqual(AgendaQueue.classify(status: 201, body: "[]"),
                       .done)
        // Sin la 023: lo pendiente se queda para cuando esté (§4).
        XCTAssertEqual(
            AgendaQueue.classify(status: 404,
                                 body: "{\"code\":\"PGRST205\"}"),
            .keepUnavailable)
        // Rechazos definitivos: salen de pendientes con aviso.
        XCTAssertEqual(
            AgendaQueue.classify(status: 400,
                                 body: "{\"code\":\"54000\"}"),
            .rejected)
        XCTAssertEqual(
            AgendaQueue.classify(status: 403,
                                 body: "{\"code\":\"42501\"}"),
            .rejected)
        XCTAssertEqual(
            AgendaQueue.classify(status: 400,
                                 body: "{\"code\":\"22023\"}"),
            .rejected)
        XCTAssertEqual(
            AgendaQueue.classify(status: 409,
                                 body: "{\"code\":\"23514\"}"),
            .rejected)
        // Pasajeros: se quedan sin tirar el cambio.
        XCTAssertEqual(AgendaQueue.classify(status: 500, body: ""),
                       .keepRetry)
        XCTAssertEqual(AgendaQueue.classify(status: 429, body: ""),
                       .keepRetry)
        XCTAssertEqual(AgendaQueue.classify(status: 401, body: ""),
                       .keepRetry)
    }

    func testMotivosDeRechazoEnLlano() {
        XCTAssertTrue(AgendaQueue.rejectionMessage(
            code: "54000", status: 400, cloudMessage: "")
            .contains("su agenda está llena (300 cosas)"))
        XCTAssertTrue(AgendaQueue.rejectionMessage(
            code: "42501", status: 403, cloudMessage: "")
            .contains("solo un admin"))
        XCTAssertTrue(AgendaQueue.rejectionMessage(
            code: "22023", status: 400, cloudMessage: "")
            .contains("hora de este móvil"))
        XCTAssertTrue(AgendaQueue.conflictMessage(.update)
            .contains("no se ha pisado"))
        XCTAssertTrue(AgendaQueue.conflictMessage(.delete)
            .contains("no se ha borrado"))
    }

    func testOpIlegibleNoSeManda() {
        var op = AgendaQueue.Op()
        op.opId = "op1"
        op.kind = .create
        op.event = event("Médico")
        op.versionAt = 1_000
        XCTAssertTrue(AgendaQueue.opLooksValid(op))
        op.event.title = "Mira timo.com"
        XCTAssertFalse(AgendaQueue.opLooksValid(op))
        op.event = event("Médico")
        op.event.elderId = "otro"
        XCTAssertFalse(AgendaQueue.opLooksValid(op), "id de otro mayor")
        op.event = event("Médico")
        op.versionAt = 0
        XCTAssertFalse(AgendaQueue.opLooksValid(op))
    }
}
