import Foundation
import XCTest
@testable import LazarilloOSFamilia

/// MedConfirmPolicy: confirmación por ocurrencia y escalado a la
/// familia pasada la ventana. Minutos absolutos de época, así la toma
/// de después de medianoche es una resta normal. Espejo de
/// MedConfirmPolicyTest (Android): los mismos vectores.
final class MedConfirmPolicyTests: XCTestCase {

    /// 09:00 como minutos de época de un día de prueba.
    private let nine: Int64 = 9 * 60
    /// 21:00, la segunda toma del día.
    private let ninePm: Int64 = 21 * 60

    func testVentanasYDefecto() {
        XCTAssertEqual(MedConfirmPolicy.normalizeWindow(30), 30)
        XCTAssertEqual(MedConfirmPolicy.normalizeWindow(60), 60)
        XCTAssertEqual(MedConfirmPolicy.normalizeWindow(120), 120)
        XCTAssertEqual(MedConfirmPolicy.normalizeWindow(45),
                       MedConfirmPolicy.defaultWindowMin)
        XCTAssertEqual(MedConfirmPolicy.normalizeWindow(0),
                       MedConfirmPolicy.defaultWindowMin)
        XCTAssertEqual(MedConfirmPolicy.normalizeWindow(-30),
                       MedConfirmPolicy.defaultWindowMin)
    }

    func testLimitesPendienteYEscalado() {
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine - 1, confirmed: false,
            fasting: false, windowMin: 60), .upcoming)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine, confirmed: false,
            fasting: false, windowMin: 60), .due)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 59, confirmed: false,
            fasting: false, windowMin: 60), .due)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 60, confirmed: false,
            fasting: false, windowMin: 60), .escalate)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 600, confirmed: false,
            fasting: false, windowMin: 60), .escalate)
        // Una ventana más corta escala antes; una inválida cae en 60.
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 30, confirmed: false,
            fasting: false, windowMin: 30), .escalate)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 30, confirmed: false,
            fasting: false, windowMin: 45), .due)
    }

    func testConfirmarUnaTomaDejaLaOtra() {
        // 09:00 confirmada, 21:00 aún por delante: solo la ocurrencia
        // de la mañana está confirmada.
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 5, confirmed: true,
            fasting: false, windowMin: 60), .confirmed)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: ninePm, nowMin: nine + 5, confirmed: false,
            fasting: false, windowMin: 60), .upcoming)
        // Y la de la noche escala con su propio reloj si nunca se confirma.
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: ninePm, nowMin: ninePm + 61, confirmed: false,
            fasting: false, windowMin: 60), .escalate)
    }

    func testAyunasNuncaConfirmaNiEscala() {
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 600, confirmed: false,
            fasting: true, windowMin: 30), .fasting)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 600, confirmed: true,
            fasting: true, windowMin: 30), .fasting)
        XCTAssertFalse(MedConfirmPolicy.shouldEscalate(.fasting,
                                                       alreadyEscalated: false))
    }

    func testEscaladoUnaVezPorOcurrencia() {
        XCTAssertTrue(MedConfirmPolicy.shouldEscalate(.escalate,
                                                      alreadyEscalated: false))
        XCTAssertFalse(MedConfirmPolicy.shouldEscalate(.escalate,
                                                       alreadyEscalated: true))
        XCTAssertFalse(MedConfirmPolicy.shouldEscalate(.due,
                                                       alreadyEscalated: false))
        XCTAssertFalse(MedConfirmPolicy.shouldEscalate(.confirmed,
                                                       alreadyEscalated: false))
    }

    func testClaveDeOcurrenciaSeparaTomasYDias() {
        let morning = MedConfirmPolicy.occurrenceKey(
            reminderId: "row-a", dateYmd: "2026-12-13", timeHm: "9:00")
        XCTAssertEqual(morning, "row-a|2026-12-13|09:00")
        XCTAssertNotEqual(morning, MedConfirmPolicy.occurrenceKey(
            reminderId: "row-b", dateYmd: "2026-12-13", timeHm: "21:00"))
        XCTAssertNotEqual(morning, MedConfirmPolicy.occurrenceKey(
            reminderId: "row-a", dateYmd: "2026-12-14", timeHm: "09:00"))
        XCTAssertEqual(morning, MedConfirmPolicy.occurrenceKey(
            reminderId: "row-a", dateYmd: "2026-12-13", timeHm: "09:00"))
    }

    func testAplazarTieneTopeYNoMueveElEscalado() {
        XCTAssertTrue(MedConfirmPolicy.canSnooze(snoozesUsed: 0))
        XCTAssertTrue(MedConfirmPolicy.canSnooze(snoozesUsed: 1))
        XCTAssertFalse(MedConfirmPolicy.canSnooze(snoozesUsed: 2))
        XCTAssertFalse(MedConfirmPolicy.canSnooze(snoozesUsed: 3))
        XCTAssertEqual(MedConfirmPolicy.nextRingMin(scheduledMin: nine,
                                                    snoozesUsed: 0), nine)
        XCTAssertEqual(MedConfirmPolicy.nextRingMin(scheduledMin: nine,
                                                    snoozesUsed: 1), nine + 15)
        XCTAssertEqual(MedConfirmPolicy.nextRingMin(scheduledMin: nine,
                                                    snoozesUsed: 2), nine + 30)
        // Ni con dos aplazamientos: la ventana sigue acabando 60
        // minutos después de la hora prevista.
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: nine, nowMin: nine + 60, confirmed: false,
            fasting: false, windowMin: 60), .escalate)
    }

    func testTomaAntesDeMedianocheEscalaDespues() {
        let late: Int64 = 23 * 60 + 30          // 23:30
        let afterMidnight: Int64 = 24 * 60 + 15 // 00:15 del día siguiente
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: late, nowMin: afterMidnight, confirmed: false,
            fasting: false, windowMin: 60), .due)
        XCTAssertEqual(MedConfirmPolicy.state(
            scheduledMin: late, nowMin: afterMidnight + 15, confirmed: false,
            fasting: false, windowMin: 60), .escalate)
    }

    func testConfirmacionTardiaActualizaElAviso() {
        XCTAssertFalse(MedConfirmPolicy.confirmedLate(
            scheduledMin: nine, confirmedMin: nine + 59, windowMin: 60))
        XCTAssertTrue(MedConfirmPolicy.confirmedLate(
            scheduledMin: nine, confirmedMin: nine + 60, windowMin: 60))
        XCTAssertEqual(MedConfirmPolicy.escalationText(title: "  Sintrom ",
                                                       timeHm: "9:00"),
                       "Sin confirmar: Sintrom de las 09:00")
        XCTAssertEqual(MedConfirmPolicy.confirmedLateText(
            title: "Sintrom", timeHm: "09:00", confirmedHm: "10:15"),
            "Confirmada a las 10:15: Sintrom de las 09:00")
        XCTAssertEqual(MedConfirmPolicy.escalationText(title: "", timeHm: "09:00"),
                       "Sin confirmar: Medicina de las 09:00")
    }
}
