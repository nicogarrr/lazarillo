import XCTest
@testable import AbueloOSFamilia

/// Tests puros de la lógica de enlace y de los avisos (sin red ni UI).
/// No se han ejecutado aquí: no hay Xcode en la máquina de trabajo.
final class FamilyLinkTextTests: XCTestCase {

    func testParseElderId() {
        XCTAssertEqual(FamilyLinkText.parseElderId("carmen-a1b2c3"), "carmen-a1b2c3")
        XCTAssertEqual(FamilyLinkText.parseElderId("maria-jose-nono-00ff11"), "maria-jose-nono-00ff11")
        XCTAssertEqual(FamilyLinkText.parseElderId("sin-sufijo"), "")
        XCTAssertEqual(FamilyLinkText.parseElderId(nil), "")
    }

    func testInviteCodeValidation() {
        XCTAssertTrue(FamilyLinkText.validInviteCode("a1b2c3d4"))
        XCTAssertTrue(FamilyLinkText.validInviteCode("  A1B2C3D4  "))
        XCTAssertFalse(FamilyLinkText.validInviteCode("ab1"))
        XCTAssertFalse(FamilyLinkText.validInviteCode("con espacios"))
    }

    func testDeviceInviteScalarUsaCaducidadDe24Horas() {
        let invite = FamilyLinkText.deviceInvite(from: "0123456789ab")
        XCTAssertEqual(invite?.code, "0123456789ab")
        let remaining = invite?.expiresAt.timeIntervalSinceNow ?? 0
        XCTAssertGreaterThan(remaining, 23 * 3600)
        XCTAssertLessThan(remaining, 25 * 3600)
    }

    func testDeviceInviteObjetoYMayusculas() {
        let invite = FamilyLinkText.deviceInvite(
            from: ["code": "ABCDEF123456", "expires": "2026-12-10T12:00:00+00:00"])
        XCTAssertEqual(invite?.code, "abcdef123456")
        let expected = ISO8601DateFormatter().date(from: "2026-12-10T12:00:00Z")
        XCTAssertEqual(invite!.expiresAt.timeIntervalSince1970,
                       expected!.timeIntervalSince1970, accuracy: 1)
    }

    func testDeviceInviteInvalido() {
        XCTAssertNil(FamilyLinkText.deviceInvite(from: nil))
        XCTAssertNil(FamilyLinkText.deviceInvite(from: ""))
        XCTAssertNil(FamilyLinkText.deviceInvite(from: "no-es-un-codigo"))
        XCTAssertNil(FamilyLinkText.deviceInvite(from: ["message": "solo un admin"]))
    }

    func testAlertParsingSaltaLosQueNoTienenTexto() {
        let rows: [[String: Any]] = [
            ["elder_id": "carmen", "alerta_id": "A-1", "nivel": "CRITICO",
             "accion": "llamar", "texto": "[Lazarillo SIMULADO] CRITICO: SOS",
             "occurred_at": "2026-12-09T12:30:00+00:00"],
            ["elder_id": "carmen", "alerta_id": "A-2", "nivel": "INFO", "texto": ""],
            ["elder_id": "paco", "alerta_id": "A-3", "nivel": "AVISO",
             "texto": "sin acuse", "occurred_at": "2026-12-09T11:00:00+00:00"]
        ]
        let alerts = AlertMessage.parse(rows)
        XCTAssertEqual(alerts.count, 2)
        XCTAssertTrue(alerts[0].id.hasPrefix("carmen|A-1|"))
        XCTAssertEqual(alerts[0].levelRank, 3)
        XCTAssertEqual(alerts[1].levelRank, 2)
    }
}
