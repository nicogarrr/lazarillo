import CryptoKit
import Foundation

/// Registro del token APNs de este iPhone (migración 028), tras flag
/// APAGADO por defecto.
///
/// Hoy la app no tiene entitlement de push ni cuenta Apple Developer
/// configurada (decisión de Nicolás), así que iOS no notifica avisos y
/// este registro no se ejecuta: `registrationEnabled` a false hace que
/// ni se pida permiso ni se llame a registerForRemoteNotifications.
/// Cuando exista cuenta + entitlement `aps-environment`, encender el
/// flag deja el token subiendo a rpc/lazarillo_register_push_token con
/// la sesión del familiar; el envío real exige además
/// PUSH_REAL_CHANNEL en el servidor (docs/CANAL-AVISO-REAL.md).
///
/// Lógica pura: la misma validación que la RPC 028 (fail-closed) y
/// decisión de cuándo registrar sin repetir en cada arranque (se guarda
/// el hash del último token registrado, nunca el token en claro).
enum PushTokenCore {
    /// Flag de registro: apagado hasta que haya APNs y piloto.
    static let registrationEnabled = false

    static let providerAPNs = "apns"
    static let platformIOS = "ios"

    /// Misma forma que exige la RPC 028 para APNs: hex de 32 a 512.
    static func isValidAPNsToken(_ token: String?) -> Bool {
        guard let token else { return false }
        let t = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (32...512).contains(t.count) else { return false }
        return t.allSatisfy { $0.isHexDigit }
    }

    /// deviceToken de APNs (Data) a hex en minúsculas, como lo guarda la 028.
    static func hexString(_ data: Data) -> String {
        data.map { String(format: "%02x", $0) }.joined()
    }

    /// ¿Toca registrar? Solo con flag, nube y sesión, token válido y
    /// distinto del último registrado en esta nube.
    static func shouldRegister(enabled: Bool, cloudConfigured: Bool,
                               hasSession: Bool, token: String?,
                               lastRegisteredHash: String?) -> Bool {
        guard enabled, cloudConfigured, hasSession,
              let token, isValidAPNsToken(token) else { return false }
        let normalized = token.trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased()
        return tokenHash(normalized) != lastRegisteredHash
    }

    /// SHA-256 en hex: recordar qué token se registró sin guardarlo.
    static func tokenHash(_ token: String) -> String {
        SHA256.hash(data: Data(token.utf8))
            .map { String(format: "%02x", $0) }.joined()
    }

    /// Argumentos de rpc/lazarillo_register_push_token (token validado).
    static func registerArgs(token: String) -> [String: Any] {
        [
            "p_provider": providerAPNs,
            "p_token": token.trimmingCharacters(in: .whitespacesAndNewlines)
                .lowercased(),
            "p_platform": platformIOS,
        ]
    }

    /// Argumentos de rpc/lazarillo_unregister_push_token.
    static func unregisterArgs(token: String) -> [String: Any] {
        [
            "p_provider": providerAPNs,
            "p_token": token.trimmingCharacters(in: .whitespacesAndNewlines)
                .lowercased(),
        ]
    }
}
