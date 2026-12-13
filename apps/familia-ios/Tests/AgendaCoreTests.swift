import Foundation
import XCTest
@testable import LazarilloOSFamilia

/// Núcleo puro de la pestaña Agenda contra el contrato docs/AGENDA.md:
/// vectores de id atado (§3), muestras de la regla de texto (§5), próxima
/// vez que toca, estado honesto con acks/refusals (§4) y cuerpos de
/// escritura que la 023 acepta. Espejo de AgendaCoreTest (Android): las
/// mismas muestras deben dar lo mismo en las dos apps de la familia.
final class AgendaCoreTests: XCTestCase {

    func testIdAtadoVectoresDelContrato() {
        XCTAssertEqual(AgendaCore.bindId(elderId: "demo",
                                         seedUuid: "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b"),
                       "0cd7ffc5-0190-744d-8a7b-9c0d1e2f3a4b")
        XCTAssertEqual(AgendaCore.bindId(elderId: "casa_prueba",
                                         seedUuid: "eeeeeeee-0000-4000-8000-000000000001"),
                       "c18cbc37-c5da-5f7f-8000-000000000001")
        XCTAssertEqual(AgendaCore.bindId(elderId: "demo2",
                                         seedUuid: "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b"),
                       "b62422c6-b00e-3c2c-8a7b-9c0d1e2f3a4b")
        // Atar dos veces da lo mismo, y el id de un mayor no vale para otro.
        let bound = AgendaCore.bindId(elderId: "demo",
                                      seedUuid: "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b") ?? ""
        XCTAssertEqual(bound, AgendaCore.bindId(elderId: "demo", seedUuid: bound))
        XCTAssertTrue(AgendaCore.idBoundTo(elderId: "demo", id: bound))
        XCTAssertFalse(AgendaCore.idBoundTo(elderId: "demo2", id: bound))
        XCTAssertTrue(AgendaCore.idBoundTo(elderId: "manolo",
                                           id: AgendaCore.newId(elderId: "manolo")))
        XCTAssertNil(AgendaCore.bindId(elderId: "demo", seedUuid: "no-es-uuid"))
    }

    func testTextoQuePasa() {
        let ok = [
            "Médico de cabecera", "Dra. Martín", "Dra.Martín", "Cumple 80 años",
            "Misa 12:00", "Cita 2026-12-17", "Cita 17/12", "Ñandú & Cía.",
            "Revisión ojos (planta 2)", "Cita 2026-12-17 10:00", "ITV 17.12.2026 10.30",
            "Análisis 9.30 h, sala 612", "Calle Mayor 12, 28001", "Cumpleaños 🎂",
            "Médico. Es a las 10", "Sr. De la Fuente", "Comida. Me recoge Paco",
            "Revisión 12 345 678", "Calle Alcalá 125, 3.º 2.ª, 28009",
        ]
        for title in ok {
            XCTAssertNil(AgendaCore.textProblem(title: title, place: ""), title)
        }
    }

    func testTextoQueNoPasa() {
        let bad = [
            "timo.com/x", "Mira www.timo", "HTTPS://x", "correos.es",
            "Fiesta.Es el día", "Escriba a t.me/ayudabanco",
            "Verifique en caixa-seguridad.eu", "is.gd/abc123", "caixabank. com",
            "Banco 900 123 456", "Llama 612345678", "Llame al 612 - 345 - 678",
            "612/345/678", "612.12.11.78", "Llame 12:30 612 34 56 78",
            "bbva. es", "caixabank .es", "caixa-ayuda.support", "santander.help",
            "bbva。com", "bbva．es", "www .bbva", "Llame 612 345  10:30  678",
        ]
        for title in bad {
            XCTAssertNotNil(AgendaCore.textProblem(title: title, place: ""), title)
        }
        // Un número partido entre título y lugar también cuenta.
        XCTAssertNotNil(AgendaCore.textProblem(title: "Llama al 61234", place: "5678"))
        // Límites de la 023: 40, no 80.
        XCTAssertNotNil(AgendaCore.textProblem(title: String(repeating: "x", count: 41),
                                               place: ""))
        // 40 letras pasan; 40 cifras no (cuentan como teléfono, §5).
        XCTAssertNil(AgendaCore.textProblem(title: String(repeating: "x", count: 40),
                                            place: ""))
        XCTAssertNotNil(AgendaCore.textProblem(
            title: "1234567890123456789012345678901234567890", place: ""))
        XCTAssertNotNil(AgendaCore.textProblem(title: "Cita",
                                               place: String(repeating: "x", count: 41)))
        XCTAssertNotNil(AgendaCore.textProblem(title: "", place: ""))
        XCTAssertNotNil(AgendaCore.textProblem(title: "Cita\tcon tabulador", place: ""))
    }

    private func event(_ date: String, _ time: String?, _ repeatKind: String)
        -> AgendaCore.Event {
        var event = AgendaCore.Event()
        event.id = AgendaCore.bindId(elderId: "demo",
                                     seedUuid: "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b") ?? ""
        event.elderId = "demo"
        event.title = "Médico"
        event.dateIso = date
        event.timeHm = time
        event.repeatKind = repeatKind
        return event
    }

    func testProximaVezQueToca() {
        XCTAssertEqual(AgendaCore.nextOccurrenceIso(event("2026-12-20", "10:00", "none"),
                                                    todayIso: "2026-12-13"),
                       "2026-12-20")
        XCTAssertNil(AgendaCore.nextOccurrenceIso(event("2026-12-01", "10:00", "none"),
                                                  todayIso: "2026-12-13"))
        XCTAssertEqual(AgendaCore.nextOccurrenceIso(event("2026-11-30", "10:00", "weekly"),
                                                    todayIso: "2026-12-13"),
                       "2026-12-14")
        XCTAssertEqual(AgendaCore.nextOccurrenceIso(event("2024-02-29", nil, "yearly"),
                                                    todayIso: "2026-12-13"),
                       "2027-02-28")
        XCTAssertEqual(AgendaCore.nextOccurrenceIso(event("2024-02-29", nil, "yearly"),
                                                    todayIso: "2027-03-01"),
                       "2028-02-29")
        XCTAssertNil(AgendaCore.parseDate("2026-02-30"))
    }

    func testEtiquetaCuando() {
        XCTAssertTrue(AgendaCore.whenLabel(event("2026-12-13", "10:00", "none"),
                                           todayIso: "2026-12-13")
            .hasPrefix("Hoy · 10:00"))
        XCTAssertTrue(AgendaCore.whenLabel(event("2026-12-14", nil, "none"),
                                           todayIso: "2026-12-13")
            .hasPrefix("Mañana"))
        XCTAssertTrue(AgendaCore.whenLabel(event("2026-12-01", "10:00", "none"),
                                           todayIso: "2026-12-13")
            .contains("ya pasó"))
        // 2026-12-19 es sábado (verificado contra calendario).
        XCTAssertTrue(AgendaCore.whenLabel(event("2026-12-19", "10:00", "none"),
                                           todayIso: "2026-12-13")
            .hasPrefix("sábado 19 dic · 10:00"))
    }

    func testOrdenProximasPrimeroYPasadasAlFinal() {
        var past = event("2026-12-01", "10:00", "none")
        past.title = "Pasada"
        var soon = event("2026-12-14", "09:00", "none")
        soon.title = "Pronto"
        var later = event("2026-12-20", "09:00", "none")
        later.title = "Luego"
        let sorted = AgendaCore.sortedForFamily([past, later, soon], todayIso: "2026-12-13")
        XCTAssertEqual(sorted.map(\.title), ["Pronto", "Luego", "Pasada"])
    }

    func testEstadoNuncaInfiereConfirmacion() {
        var event = event("2026-12-14", "10:00", "none")
        event.versionAt = 1000
        var ack = AgendaCore.Ack()
        ack.sameDayAt = "2026-12-14T09:00:00+01:00"
        XCTAssertTrue(AgendaCore.statusLabel(event, ack: ack, refusal: nil,
                                             todayIso: "2026-12-13")
            .contains("sin confirmar"))
        ack.seenAt = "2026-12-14T09:01:00+01:00"
        XCTAssertTrue(AgendaCore.statusLabel(event, ack: ack, refusal: nil,
                                             todayIso: "2026-12-13")
            .contains("aún no lo ha confirmado"))
        ack.confirmedAt = "2026-12-14T09:02:00+01:00"
        ack.confirmMethod = "voice"
        let confirmed = AgendaCore.statusLabel(event, ack: ack, refusal: nil,
                                               todayIso: "2026-12-13")
        XCTAssertTrue(confirmed.contains("Confirmado") && confirmed.contains("por voz"),
                      confirmed)
        // Refusal de otra versión no cuenta; de esta versión, manda.
        var refusal = AgendaCore.Refusal()
        refusal.versionAt = 999
        refusal.reason = "invalid"
        XCTAssertTrue(AgendaCore.statusLabel(event, ack: ack, refusal: refusal,
                                             todayIso: "2026-12-13")
            .contains("Confirmado"))
        refusal.versionAt = 1000
        XCTAssertTrue(AgendaCore.statusLabel(event, ack: ack, refusal: refusal,
                                             todayIso: "2026-12-13")
            .contains("no pudo leerla"))
        refusal.versionAt = 0
        XCTAssertTrue(AgendaCore.statusLabel(event, ack: ack, refusal: refusal,
                                             todayIso: "2026-12-13")
            .contains("Confirmado"))
    }

    func testCuerposDeEscritura() throws {
        var event = event("2026-12-20", "10:00", "weekly")
        event.place = "Centro de salud"
        let body = try AgendaCore.eventPayload(event, versionAt: 123456789)
        XCTAssertEqual(body["event_date"] as? String, "2026-12-20")
        XCTAssertEqual(body["event_time"] as? String, "10:00")
        XCTAssertEqual((body["version_at"] as? NSNumber)?.int64Value, 123456789)
        XCTAssertNil(body["active"])
        event.timeHm = nil
        XCTAssertTrue(try AgendaCore.eventPayload(event, versionAt: 1)["event_time"] is NSNull)
        let deletion = AgendaCore.deletePayload(versionAt: 42)
        XCTAssertEqual(deletion["active"] as? Bool, false)
        XCTAssertEqual((deletion["version_at"] as? NSNumber)?.int64Value, 42)
        XCTAssertEqual(AgendaCore.nextVersion(nowMs: 1000, previousVersionAt: 2000), 2001)
        XCTAssertEqual(AgendaCore.nextVersion(nowMs: 3000, previousVersionAt: 2000), 3000)
        // Falla cerrado: texto con enlace o id de otro mayor no sale.
        event.title = "Mira timo.com"
        XCTAssertThrowsError(try AgendaCore.eventPayload(event, versionAt: 1))
        var other = self.event("2026-12-20", "10:00", "none")
        other.elderId = "otro"
        XCTAssertThrowsError(try AgendaCore.eventPayload(other, versionAt: 1))
        // PATCH condicionado a la fila leída, con updated_at escapado.
        XCTAssertEqual(
            AgendaCore.patchPath(eventId: "abc", updatedAtRead: "2026-12-13T10:00:00+01:00"),
            "elder_events?id=eq.abc&updated_at=eq.2026-12-13T10%3A00%3A00%2B01%3A00")
        XCTAssertEqual(AgendaCore.patchPath(eventId: "abc", updatedAtRead: ""),
                       "elder_events?id=eq.abc")
    }

    func testHoraDeFilaPostgrest() {
        XCTAssertEqual(AgendaCore.timeHmFromRow("10:00:00"), "10:00")
        XCTAssertNil(AgendaCore.timeHmFromRow(nil))
        XCTAssertNil(AgendaCore.timeHmFromRow(""))
        XCTAssertNil(AgendaCore.timeHmFromRow("25:00:00"))
    }
}
