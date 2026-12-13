import Foundation
import XCTest
@testable import LazarilloOSFamilia

/// Registro de token APNs (028) tras flag apagado: validación espejo de
/// la RPC y decisión de registrar sin repetir. Puro, sin red ni APNs.
/// No compilado aquí (sin Xcode): corre en CI macOS cuando exista.
final class PushTokenCoreTests: XCTestCase {

    private let token = String(repeating: "a1b2c3d4", count: 8) // 64 hex

    func testFlagApagadoPorDefecto() {
        XCTAssertFalse(PushTokenCore.registrationEnabled,
                       "registrar exige APNs + piloto: flag apagado")
        XCTAssertFalse(PushTokenCore.shouldRegister(
            enabled: PushTokenCore.registrationEnabled,
            cloudConfigured: true, hasSession: true,
            token: token, lastRegisteredHash: nil))
    }

    func testValidaFormaAPNsComoLaRpc() {
        XCTAssertTrue(PushTokenCore.isValidAPNsToken(token))
        XCTAssertTrue(PushTokenCore.isValidAPNsToken(token.uppercased()))
        XCTAssertFalse(PushTokenCore.isValidAPNsToken(nil))
        XCTAssertFalse(PushTokenCore.isValidAPNsToken(""))
        XCTAssertFalse(PushTokenCore.isValidAPNsToken("corto"))
        XCTAssertFalse(PushTokenCore.isValidAPNsToken(token + "zz"))
        XCTAssertFalse(PushTokenCore.isValidAPNsToken(
            String(repeating: "a", count: 513)))
    }

    func testHexDesdeData() {
        XCTAssertEqual(PushTokenCore.hexString(Data([0x00, 0xab, 0xff, 0x10])),
                       "00abff10")
        XCTAssertEqual(PushTokenCore.hexString(Data()), "")
    }

    func testSoloRegistraConFlagNubeSesionYTokenNuevo() {
        XCTAssertTrue(PushTokenCore.shouldRegister(
            enabled: true, cloudConfigured: true, hasSession: true,
            token: token, lastRegisteredHash: nil))
        XCTAssertFalse(PushTokenCore.shouldRegister(
            enabled: true, cloudConfigured: false, hasSession: true,
            token: token, lastRegisteredHash: nil))
        XCTAssertFalse(PushTokenCore.shouldRegister(
            enabled: true, cloudConfigured: true, hasSession: false,
            token: token, lastRegisteredHash: nil))
        XCTAssertFalse(PushTokenCore.shouldRegister(
            enabled: true, cloudConfigured: true, hasSession: true,
            token: "malo", lastRegisteredHash: nil))
        XCTAssertFalse("mismo token ya registrado no se repite",
                       PushTokenCore.shouldRegister(
                        enabled: true, cloudConfigured: true, hasSession: true,
                        token: token,
                        lastRegisteredHash: PushTokenCore.tokenHash(token)))
        XCTAssertTrue("token rotado sí se registra",
                      PushTokenCore.shouldRegister(
                        enabled: true, cloudConfigured: true, hasSession: true,
                        token: String(repeating: "f0", count: 32),
                        lastRegisteredHash: PushTokenCore.tokenHash(token)))
    }

    func testHashEstableSinGuardarElToken() {
        let hash = PushTokenCore.tokenHash(token)
        XCTAssertEqual(hash.count, 64)
        XCTAssertEqual(hash, PushTokenCore.tokenHash(token))
        XCTAssertFalse(hash.contains(token))
    }

    func testArgumentosRpcNormalizanAMinusculas() {
        let args = PushTokenCore.registerArgs(token: token.uppercased())
        XCTAssertEqual(args["p_provider"] as? String, "apns")
        XCTAssertEqual(args["p_token"] as? String, token)
        XCTAssertEqual(args["p_platform"] as? String, "ios")
        let out = PushTokenCore.unregisterArgs(token: token.uppercased())
        XCTAssertEqual(out["p_token"] as? String, token)
    }
}
