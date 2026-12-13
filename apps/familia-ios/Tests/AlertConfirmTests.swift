import Foundation
import XCTest
@testable import LazarilloOSFamilia

/// Confirmaciones Voy/Llamo/No puedo (migración 022): cuerpo de la
/// RPC y textos, espejo de AlertsCore.confirmBody +
/// FamilyStore.confirmAlert (Android).
final class AlertConfirmTests: XCTestCase {

    func testConfirmBodyLlevaMensajeYTipo() {
        let args = AlertConfirm.args(messageId: 42, kind: "voy")
        XCTAssertEqual((args["p_message_id"] as? NSNumber)?.int64Value,
                       42)
        XCTAssertEqual(args["p_kind"] as? String, "voy")
        let noPuedo = AlertConfirm.args(messageId: 7, kind: "no_puedo")
        XCTAssertEqual(noPuedo["p_kind"] as? String, "no_puedo")
    }

    func testSoloTresTiposValidos() {
        XCTAssertTrue(AlertConfirm.isValid("voy"))
        XCTAssertTrue(AlertConfirm.isValid("llamo"))
        XCTAssertTrue(AlertConfirm.isValid("no_puedo"))
        XCTAssertFalse(AlertConfirm.isValid(""))
        XCTAssertFalse(AlertConfirm.isValid("resuelto"))
    }

    func testTextosDeConfirmacion() {
        XCTAssertEqual(AlertConfirm.toast(kind: "voy"),
                       "Confirmado: vas tú.")
        XCTAssertEqual(AlertConfirm.toast(kind: "llamo"),
                       "Confirmado: llamas tú.")
        XCTAssertEqual(
            AlertConfirm.toast(kind: "no_puedo"),
            "Confirmado: no puedes. Se avisa al siguiente.")
    }
}
