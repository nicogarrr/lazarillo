import XCTest
@testable import LazarilloOSFamilia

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

    func testUserIdDelJWT() {
        let token = "eyJhbGciOiJub25lIn0.eyJzdWIiOiJhYmMifQ."
        XCTAssertEqual(FamilyStore.userId(fromJWT: token), "abc")
        XCTAssertNil(FamilyStore.userId(fromJWT: ""))
        XCTAssertNil(FamilyStore.userId(fromJWT: "no-es-un-jwt"))
        XCTAssertNil(FamilyStore.userId(fromJWT: "a.@@@@."))
    }

    func testJoinBodyLlevaElCodigoDeLaFuncion() {
        let body = FamilyLinkText.joinBody("  A1B2C3D4 ")
        XCTAssertEqual(body["invite_code"] as? String, "A1B2C3D4")
        XCTAssertNil(body["p_invite_code"])
    }

    func testRateLimitEnErrores() {
        XCTAssertTrue(FamilyLinkText.describeError(status: 429, body: nil)
            .contains("Demasiados intentos"))
        XCTAssertTrue(FamilyLinkText.describeError(
            status: 400, body: ["error": "rate limit exceeded"])
            .contains("Demasiados intentos"))
    }

    func testMensajesDelBorrado() {
        XCTAssertEqual(DataDeletionOutcome.deleted(accountDeleted: true, accountUnavailable: false)
            .message, "Tus datos y tu cuenta se han borrado.")
        let sinCuenta = DataDeletionOutcome.deleted(accountDeleted: false, accountUnavailable: true)
        XCTAssertTrue(sinCuenta.message.contains("Tus datos se han borrado"))
        XCTAssertTrue(sinCuenta.message.contains("soporte"))
        XCTAssertFalse(DataDeletionOutcome.failed("x").dataDeleted)
        XCTAssertTrue(DataDeletionOutcome.partiallyDeleted(authError: "x").dataDeleted)
    }

    func testParsingAcuseYResolucion() {
        let rows: [[String: Any]] = [
            ["id": 42, "elder_id": "carmen", "alerta_id": "A-1", "nivel": "AVISO",
             "texto": "sigue sin acuse", "occurred_at": "2026-12-09T11:00:00+00:00",
             "acknowledged_at": "2026-12-09T11:05:00+00:00",
             "acknowledged_by": "user-1", "resolved_at": NSNull()],
            ["id": 43, "elder_id": "carmen", "alerta_id": "A-2", "nivel": "CRITICO",
             "texto": "SOS atendido", "occurred_at": "2026-12-09T10:00:00+00:00",
             "acknowledged_at": "2026-12-09T10:01:00+00:00",
             "acknowledged_by": "user-1",
             "resolved_at": "2026-12-09T10:04:00+00:00", "resolved_by": "user-2"],
            ["id": 44, "elder_id": "carmen", "alerta_id": "A-3", "nivel": "INFO",
             "texto": "sin tocar", "occurred_at": "2026-12-09T09:00:00+00:00"]
        ]
        let alerts = AlertMessage.parse(rows)
        XCTAssertEqual(alerts.count, 3)
        XCTAssertEqual(alerts[0].messageId, 42)
        XCTAssertTrue(alerts[0].acknowledged)
        XCTAssertFalse(alerts[0].resolved)
        XCTAssertFalse(alerts[0].pendingAck)
        XCTAssertEqual(alerts[0].resolvedAt, "")
        XCTAssertTrue(alerts[1].resolved)
        XCTAssertEqual(alerts[1].resolvedBy, "user-2")
        XCTAssertTrue(alerts[2].pendingAck)
        XCTAssertTrue(alerts[0].statusLabel(currentUserId: "user-1")
            .hasPrefix("Atendido por ti"))
        XCTAssertFalse(alerts[0].statusLabel(currentUserId: "otro")
            .hasPrefix("Atendido por ti"))
        XCTAssertTrue(alerts[0].statusLabel(currentUserId: "otro")
            .hasPrefix("Atendido por un familiar"))
        XCTAssertTrue(alerts[1].statusLabel(currentUserId: nil).hasPrefix("Resuelto"))
        XCTAssertEqual(alerts[2].statusLabel(currentUserId: nil), "")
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

    func testFamilyLinkPayloadTieneElContrato() {
        let json = FamilyLinkPayload.json(
            familyId: "fam-1", familyName: "Familia García", inviteCode: "a1b2c3d4",
            elderId: "carmen-a1b2c3", elderName: "Carmen", profile: "medio",
            supabaseUrl: "https://casa.supabase.co",
            anonKey: "PUBLIC_ANON_KEY_1234567890", deviceClaimCode: "0123456789ab")
        XCTAssertNotNil(json)
        let object = try! JSONSerialization.jsonObject(with: Data(json!.utf8)) as! [String: Any]
        XCTAssertEqual(object["v"] as? Int, 1)
        XCTAssertEqual(object["type"] as? String, "lazarillo.family-link")
        XCTAssertEqual(object["family_id"] as? String, "fam-1")
        XCTAssertEqual(object["elder_id"] as? String, "carmen-a1b2c3")
        XCTAssertEqual(object["profile"] as? String, "medio")
        XCTAssertEqual(object["supabase_anon_key"] as? String, "PUBLIC_ANON_KEY_1234567890")
        XCTAssertEqual(object["device_claim_code"] as? String, "0123456789ab")
    }

    func testFamilyLinkDeepLinkYClavePrivada() {
        let json = FamilyLinkPayload.json(
            familyId: "fam-1", familyName: "F", inviteCode: "",
            elderId: "carmen", elderName: "Carmen", profile: "esencial",
            supabaseUrl: "https://casa.supabase.co",
            anonKey: "PUBLIC_ANON_KEY_1234567890", deviceClaimCode: "")!
        let link = FamilyLinkPayload.deepLink(json)
        XCTAssertTrue(link.hasPrefix(FamilyLinkPayload.deepLinkPrefix))
        let encoded = String(link.dropFirst(FamilyLinkPayload.deepLinkPrefix.count))
        var base64 = encoded.replacingOccurrences(of: "-", with: "+")
            .replacingOccurrences(of: "_", with: "/")
        while base64.count % 4 != 0 { base64 += "=" }
        let decoded = String(data: Data(base64Encoded: base64)!, encoding: .utf8)
        XCTAssertEqual(decoded, json)

        let role = Data("{\"role\":\"service_role\"}".utf8).base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
        let serviceRole = "eyJhbGciOiJub25lIn0." + role + ".firma"
        XCTAssertFalse(FamilyLinkPayload.isPublicAnonKey(serviceRole))
        XCTAssertFalse(FamilyLinkPayload.isPublicAnonKey("service_role_1234567890"))
        XCTAssertNil(FamilyLinkPayload.json(
            familyId: "fam-1", familyName: "F", inviteCode: "",
            elderId: "carmen", elderName: "Carmen", profile: "esencial",
            supabaseUrl: "http://casa.supabase.co",
            anonKey: "PUBLIC_ANON_KEY_1234567890", deviceClaimCode: ""))
    }
}
