import Foundation
import Security

/// Secretos de la app en el Keychain (contraseña del login y tokens de Supabase Auth).
/// Antes vivían en UserDefaults; `read(_:migratingFrom:)` mueve el valor la primera vez
/// y borra la copia antigua. Nunca se registra el valor.
enum Keychain {
    private static let service = "org.lazarillo.familia"

    private static func baseQuery(_ account: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: account]
    }

    private static func readItem(_ account: String) -> String? {
        var query = baseQuery(account)
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        guard status == errSecSuccess, let data = item as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private static func writeItem(_ value: String, account: String) {
        let data = Data(value.utf8)
        let attributes: [String: Any] = [
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        ]
        let status = SecItemUpdate(baseQuery(account) as CFDictionary, attributes as CFDictionary)
        if status == errSecItemNotFound {
            var item = baseQuery(account)
            item.merge(attributes) { _, new in new }
            SecItemAdd(item as CFDictionary, nil)
        }
    }

    static func delete(_ account: String) {
        SecItemDelete(baseQuery(account) as CFDictionary)
    }

    /// Lee del Keychain; si no está, migra el valor que aún viva en UserDefaults.
    static func read(_ account: String, migratingFrom defaults: UserDefaults = .standard) -> String? {
        if let value = readItem(account) {
            if defaults.object(forKey: account) != nil {
                defaults.removeObject(forKey: account)
            }
            return value
        }
        guard let legacy = defaults.string(forKey: account) else { return nil }
        writeItem(legacy, account: account)
        defaults.removeObject(forKey: account)
        return legacy
    }

    /// Guarda en el Keychain (vacío = borrar) y elimina cualquier copia en UserDefaults.
    static func write(_ value: String, account: String, clearingDefaults defaults: UserDefaults = .standard) {
        if value.isEmpty {
            delete(account)
        } else {
            writeItem(value, account: account)
        }
        defaults.removeObject(forKey: account)
    }

    /// Como read(_:migratingFrom:) pero para un número guardado como texto en el Keychain
    /// o, en versiones antiguas, como Double en UserDefaults (auth_expires).
    static func readDouble(_ account: String, migratingFrom defaults: UserDefaults = .standard) -> Double? {
        if let value = read(account, migratingFrom: defaults) {
            return Double(value)
        }
        guard defaults.object(forKey: account) != nil else { return nil }
        let legacy = defaults.double(forKey: account)
        writeItem(String(legacy), account: account)
        defaults.removeObject(forKey: account)
        return legacy
    }
}
