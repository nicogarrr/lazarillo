import Foundation

enum FamilyLinkPayload {
    static let version = 1
    static let type = "lazarillo.family-link"
    static let deepLinkPrefix = "lazarilloos://familia?v=1&data="

    static func json(familyId: String, familyName: String, inviteCode: String,
                     elderId: String, elderName: String, profile: String,
                     supabaseUrl: String, anonKey: String, deviceClaimCode: String,
                     createdAt: Date = Date()) -> String? {
        let url = supabaseUrl.trimmingCharacters(in: .whitespacesAndNewlines)
        guard validSupabaseUrl(url), isPublicAnonKey(anonKey) else { return nil }
        let body: [String: Any] = [
            "v": version,
            "type": type,
            "family_id": familyId.trimmingCharacters(in: .whitespacesAndNewlines),
            "family_name": familyName.trimmingCharacters(in: .whitespacesAndNewlines),
            "invite_code": inviteCode.trimmingCharacters(in: .whitespacesAndNewlines),
            "elder_id": elderId.trimmingCharacters(in: .whitespacesAndNewlines),
            "elder_name": elderName.trimmingCharacters(in: .whitespacesAndNewlines),
            "profile": normalizeProfile(profile),
            "supabase_url": url,
            "supabase_anon_key": anonKey.trimmingCharacters(in: .whitespacesAndNewlines),
            "device_claim_code": deviceClaimCode.trimmingCharacters(in: .whitespacesAndNewlines),
            "created_at": Int(createdAt.timeIntervalSince1970 * 1000)
        ]
        guard let data = try? JSONSerialization.data(withJSONObject: body, options: [.sortedKeys]) else {
            return nil
        }
        return String(data: data, encoding: .utf8)
    }

    static func deepLink(_ json: String) -> String {
        deepLinkPrefix + base64Url(json)
    }

    static func shareText(_ json: String) -> String {
        "LazarilloOS · datos de vinculación\n\n\(deepLink(json))\n\n\(json)"
    }

    static func validSupabaseUrl(_ url: String) -> Bool {
        url.range(of: "^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/?$", options: .regularExpression) != nil
    }

    static func isPublicAnonKey(_ key: String) -> Bool {
        let value = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard value.count >= 20,
              value.rangeOfCharacter(from: .whitespacesAndNewlines) == nil else { return false }
        let lower = value.lowercased()
        if lower.contains("service_role") || lower.contains("private_key") { return false }
        let parts = value.split(separator: ".")
        if parts.count == 3,
           let data = base64UrlDecode(String(parts[1])),
           let object = try? JSONSerialization.jsonObject(with: data),
           let claims = object as? [String: Any],
           let role = claims["role"] as? String,
           role == "service_role" {
            return false
        }
        return true
    }

    static func normalizeProfile(_ profile: String) -> String {
        let value = profile.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return value == "medio" || value == "avanzado" ? value : "esencial"
    }

    private static func base64Url(_ text: String) -> String {
        Data(text.utf8).base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }

    private static func base64UrlDecode(_ text: String) -> Data? {
        var value = text.replacingOccurrences(of: "-", with: "+")
            .replacingOccurrences(of: "_", with: "/")
        while value.count % 4 != 0 { value += "=" }
        return Data(base64Encoded: value)
    }
}
