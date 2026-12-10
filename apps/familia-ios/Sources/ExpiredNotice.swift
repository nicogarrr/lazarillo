import Foundation

/// Metadatos para la familia, sin número ni texto del mensaje.
struct ExpiredNotice: Identifiable {
    static let columns = "elder_id,id,kind,sender,known,call_count,happened_at,seen_at,expired_at"
    let id: String
    let elderId: String
    let title: String
    let happenedAt: Date
    let expiredAt: Date
    let seen: Bool

    init?(row: [String: Any]) {
        guard let id = row["id"] as? String, !id.isEmpty,
              let elderId = row["elder_id"] as? String, !elderId.isEmpty,
              let kind = row["kind"] as? String, kind == "call" || kind == "sms",
              let happenedAt = Self.date(row["happened_at"]),
              let expiredAt = Self.date(row["expired_at"]), expiredAt >= happenedAt else { return nil }
        self.id = id
        self.elderId = elderId
        self.happenedAt = happenedAt
        self.expiredAt = expiredAt
        seen = Self.date(row["seen_at"]) != nil
        let sender = (row["sender"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let label = row["known"] as? Bool == true && !sender.isEmpty ? sender : "número desconocido"
        let count = row["call_count"] as? Int ?? 1
        if kind == "sms" { title = "Mensaje de \(label)" }
        else { title = (count > 1 ? "\(count) llamadas perdidas de " : "Llamada perdida de ") + label }
    }

    func isRecent(at now: Date) -> Bool { expiredAt >= now.addingTimeInterval(-7 * 24 * 60 * 60) }

    private static func date(_ value: Any?) -> Date? {
        guard let value = value as? String else { return nil }
        let parser = ISO8601DateFormatter()
        parser.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = parser.date(from: value) { return date }
        parser.formatOptions = [.withInternetDateTime]
        return parser.date(from: value)
    }
}
