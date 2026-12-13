import Foundation
import XCTest
@testable import LazarilloOSFamilia

/// Tarjeta familia de volumen mínimo (tras flag): pasos de 10 sin
/// bajar del suelo de emergencia, payload del upsert a
/// elder_volume_settings y texto del aviso de forzado. Espejo de
/// RemoteVolumeCardTest (Android).
final class RemoteVolumeCardTests: XCTestCase {

    func testFlagApagadoPorDefecto() {
        XCTAssertFalse(RemoteVolumeCard.enabled)
    }

    func testSinFilaEnLaNubeTodoAlMaximo() {
        let s = RemoteVolumeCard.State.fromCloud(nil)
        XCTAssertEqual(s.draft.ring, 100)
        XCTAssertFalse(s.dirty)
        XCTAssertTrue(s.summary.contains("todo al máximo"))
    }

    func testBajarNuncaCruzaElSuelo() {
        var s = RemoteVolumeCard.State.fromCloud(
            RemoteVolumeCard.Levels(ring: 60, call: 50, media: 40))
        s = s.stepped(group: RemoteVolumeCard.ring, delta: -5)
        s = s.stepped(group: RemoteVolumeCard.call, delta: -5)
        s = s.stepped(group: RemoteVolumeCard.media, delta: -5)
        XCTAssertEqual(s.draft.ring, 50)
        XCTAssertEqual(s.draft.call, 40)
        XCTAssertEqual(s.draft.media, 30)
        XCTAssertFalse(s.canLower(group: RemoteVolumeCard.ring))
        XCTAssertTrue(s.dirty)
    }

    func testSubirNoPasaDeCien() {
        var s = RemoteVolumeCard.State.fromCloud(
            RemoteVolumeCard.Levels(ring: 90, call: 90, media: 90))
        s = s.stepped(group: RemoteVolumeCard.ring, delta: 5)
        XCTAssertEqual(s.draft.ring, 100)
        XCTAssertFalse(s.canRaise(group: RemoteVolumeCard.ring))
    }

    func testPayloadDelUpsert() {
        let body = RemoteVolumeCard.settingsPayload(
            elderId: "mayor-1",
            levels: RemoteVolumeCard.Levels(ring: 70, call: 60,
                                            media: 50))
        XCTAssertEqual(
            body,
            "{\"elder_id\":\"mayor-1\",\"ring_pct\":70,"
                + "\"call_pct\":60,\"media_pct\":50}")
    }

    func testPayloadBajoSueloFallaCerrado() {
        // Fail-closed: nada se envía bajo el suelo.
        XCTAssertNil(RemoteVolumeCard.settingsPayload(
            elderId: "mayor-1",
            levels: RemoteVolumeCard.Levels(ring: 30, call: 60,
                                            media: 50)))
        XCTAssertNil(RemoteVolumeCard.settingsBody(
            elderId: "mayor-1",
            levels: RemoteVolumeCard.Levels(ring: 30, call: 60,
                                            media: 50)))
    }

    func testFilaInvalidaDeLaNubeEsNil() {
        XCTAssertNil(RemoteVolumeCard.levelsFromRow(
            ring: 30, call: 60, media: 50))
        XCTAssertEqual(RemoteVolumeCard.levelsFromRow(
            ring: 70, call: 60, media: 50)?.ring, 70)
    }

    func testAvisoDeForzadoConContador() {
        XCTAssertTrue(RemoteVolumeCard.forcedNoticeText(
            grp: "ring", count: 1).contains("timbre"))
        XCTAssertTrue(RemoteVolumeCard.forcedNoticeText(
            grp: "ring", count: 3).contains("3 veces hoy"))
    }
}
