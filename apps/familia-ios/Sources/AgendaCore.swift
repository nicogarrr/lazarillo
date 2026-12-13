import CryptoKit
import Foundation

/*
 * Adaptado del proyecto de origen v0.3.0 (commit 0f4425b) bajo licencia
 * MIT; atribución completa en NOTICE y LICENSES/ en la raíz del repo.
 * Adaptado a LazarilloOs: sin firma
 * HMAC ni clave anon; autorización por Supabase Auth + RLS (migración 023)
 * y contrato docs/AGENDA.md, que manda si algo no cuadra. Espejo del
 * AgendaCore de familia Android: misma regla de texto, mismo id atado y
 * mismos cuerpos de escritura, para que una cita valga igual venga del
 * iPhone o del Android de la familia.
 */

/// Motivo por el que una cita no puede salir hacia la nube (falla cerrado).
struct AgendaProblem: Error {
    let message: String
}

/// Núcleo puro de la pestaña Agenda (familia iOS): modelo de una cita,
/// regla de texto de docs/AGENDA.md §5 (la misma que aplica la base en la
/// 023: título 1-40, lugar 0-40, sin enlaces ni teléfonos), id atado al
/// mayor (§3), versión monótona, cuerpos de escritura y estado que se le
/// enseña a la familia a partir de acks/refusals. Sin SwiftUI: se prueba
/// en AgendaCoreTests. Quien pinta es AgendaTab y quien habla con la
/// nube, FamilyStore.
enum AgendaCore {
    static let maxTitleChars = 40
    static let maxPlaceChars = 40
    static let leadChoices = [15, 30, 60, 120, 180]
    static let repeats = ["none", "weekly", "yearly"]
    static let repeatLabels = ["Una vez", "Cada semana", "Cada año"]

    /// Una cita activa tal como la devuelve elder_events (023).
    struct Event: Identifiable, Equatable {
        var id = ""
        var elderId = ""
        var title = ""
        var place = ""
        /// Fecha de pared ISO (yyyy-MM-dd), sin zona.
        var dateIso = ""
        /// Hora de pared HH:MM, o nil = todo el día.
        var timeHm: String?
        var repeatKind = "none"
        var remindDayBefore = true
        var remindSameDay = true
        var leadMinutes = 60
        var versionAt: Int64 = 0
        /// updated_at leído de la nube: condición del PATCH (docs/AGENDA.md §4).
        var updatedAt = ""
    }

    /// Lo que hizo su móvil un día de la cita (elder_event_acks, solo lectura aquí).
    struct Ack: Equatable {
        var eventId = ""
        var elderId = ""
        var occurrenceDate = ""
        var dayBeforeAt = ""
        var sameDayAt = ""
        var spokenAt = ""
        var seenAt = ""
        var confirmedAt = ""
        var confirmMethod = ""
    }

    /// Una cita que su móvil no quiso enseñar (elder_event_refusals).
    struct Refusal: Equatable {
        var eventId = ""
        var elderId = ""
        var versionAt: Int64 = 0
        var reason = ""
    }

    // MARK: Identidad y versión (docs/AGENDA.md §3)

    /// Id atado a su mayor: los 16 primeros hex de sha256(elder + "/" + últimos
    /// 17 caracteres del uuid semilla) sustituyen el principio del uuid. Atar
    /// dos veces da lo mismo. La 023 lo exige en cada escritura.
    /// Devuelve nil si la semilla no es un uuid de 36 caracteres.
    static func bindId(elderId: String, seedUuid: String) -> String? {
        let seed = seedUuid.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard seed.count == 36 else { return nil }
        let rest = String(seed.dropFirst(19)) // 17 últimos caracteres
        let digest = SHA256.hash(data: Data((elderId + "/" + rest).utf8))
        let hex = digest.map { String(format: "%02x", $0) }.joined()
        return String(hex.prefix(8)) + "-" + String(hex.dropFirst(8).prefix(4))
            + "-" + String(hex.dropFirst(12).prefix(4)) + String(seed.dropFirst(18))
    }

    /// Id nuevo para una cita de este mayor (uuid aleatorio atado).
    static func newId(elderId: String) -> String {
        // La semilla es un uuid recién generado: bindId no puede fallar.
        bindId(elderId: elderId, seedUuid: UUID().uuidString.lowercased()) ?? ""
    }

    /// ¿Este id está atado a este mayor? (lo que comprueba el CHECK de la 023).
    static func idBoundTo(elderId: String, id: String) -> Bool {
        guard let bound = bindId(elderId: elderId, seedUuid: id) else { return false }
        return bound == id.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }

    /// Versión de un cambio: ahora, y siempre estrictamente mayor que la anterior.
    static func nextVersion(nowMs: Int64, previousVersionAt: Int64) -> Int64 {
        max(nowMs, previousVersionAt + 1)
    }

    // MARK: Regla de texto (docs/AGENDA.md §5)

    // Enlace pegado al punto (o con espacios antes): no pasa nunca. Con
    // espacios tras el punto solo cuentan los finales fuertes al final del
    // texto, para que «Médico. Es a las 10» y «Sr. De la Fuente» pasen (§5).
    private static let tld = "(com|net|org|es|info|xyz|top|ly|me|io|eu|gd|co|cc|tk|ws"
        + "|biz|pro|click|link|online|site|app|shop|store|live|vip|bank|cat|gal|eus|fr"
        + "|pt|uk|de|it|ru|cn|us|tv|to|be|ch|nl|ml|ga|cf|gq|buzz|icu|fun|club|bit|lat"
        + "|mx|ar|cl|support|help|page|web|tech|center|services|secure|pay|cash|email"
        + "|mobi|digital|cloud|news|today|space|website)"
    private static let linkPattern = regex(
        #"(?i)([a-z]{2,10}://|www\s*\.|[a-z0-9-]\.[a-z]{2,}/"#
            + #"|[a-z0-9-]\s*\."# + tld + #"(?![a-z0-9])"#
            + #"|[a-z0-9-]\s*\.\s{1,2}"# + tld + #"(?![a-z0-9\s]))"#)
    // Una fecha u hora con cifras a 3 caracteres o menos por delante no se
    // quita: «612.12.11.78» sigue contando como teléfono (§5).
    private static let notAfterDigits =
        #"(?<![0-9])(?<![0-9][^0-9A-Za-z])"#
            + #"(?<![0-9][^0-9A-Za-z][^0-9A-Za-z])"#
            + #"(?<![0-9][^0-9A-Za-z][^0-9A-Za-z][^0-9A-Za-z])"#
    private static let dateLikePattern = regex(
        notAfterDigits
            + #"((19|20)[0-9]{2}[./-](0?[1-9]|1[0-2])[./-](0?[1-9]|[12][0-9]|3[01])"#
            + #"|(0?[1-9]|[12][0-9]|3[01])[./-](0?[1-9]|1[0-2])[./-]((19|20)[0-9]{2}|[0-9]{2})"#
            + #"|(0?[1-9]|[12][0-9]|3[01])/(0?[1-9]|1[0-2]))(?![0-9])"#)
    private static let timeLikePattern = regex(
        notAfterDigits + #"([01]?[0-9]|2[0-3])[.:hH][0-5][0-9](?![0-9])"#)

    private static func regex(_ pattern: String) -> NSRegularExpression {
        // Patrones constantes del contrato §5, los mismos que Android.
        // swiftlint:disable:next force_try
        try! NSRegularExpression(pattern: pattern)
    }

    private static func matches(_ pattern: NSRegularExpression, in text: String) -> Bool {
        pattern.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil
    }

    /// Motivo de rechazo en español, o nil si título y lugar pueden ir a la agenda.
    static func textProblem(title: String, place: String) -> String? {
        let t = title.trimmingCharacters(in: .whitespacesAndNewlines)
        let p = place.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.isEmpty { return "Falta qué es la cita." }
        if t.unicodeScalars.count > maxTitleChars {
            return "El título es demasiado largo (máximo 40 letras)."
        }
        if p.unicodeScalars.count > maxPlaceChars {
            return "El lugar es demasiado largo (máximo 40 letras)."
        }
        if hasOddChar(t) || hasOddChar(p) {
            return "Hay caracteres que su móvil no puede leer. Escríbelo con letras y números normales."
        }
        // trim: sin él, el espacio de unión deja «caixabank. com » sin final
        // de texto y el enlace con espacios tras el punto se colaba.
        let all = normalize(t + " " + p).trimmingCharacters(in: .whitespacesAndNewlines)
        if matches(linkPattern, in: all) { return "La agenda no admite enlaces." }
        if hasPhone(normalizedAll: all) { return "La agenda no admite números de teléfono." }
        return nil
    }

    /// Puntos de ancho completo e ideográfico cuentan como punto; NBSP como espacio (§5).
    private static func normalize(_ s: String) -> String {
        s.replacingOccurrences(of: "\u{3002}", with: ".")
            .replacingOccurrences(of: "\u{FF0E}", with: ".")
            .replacingOccurrences(of: "\u{FF61}", with: ".")
            .replacingOccurrences(of: "\u{00A0}", with: " ")
            .replacingOccurrences(of: "\u{202F}", with: " ")
    }

    private static func hasOddChar(_ s: String) -> Bool {
        for scalar in s.unicodeScalars {
            let cp = scalar.value
            if cp < 0x20 || (cp >= 0x7F && cp <= 0x9F) { return true }
            if [0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180E,
                0x2800, 0x3164, 0xFEFF, 0xFFA0].contains(cp) { return true }
            if cp >= 0x200B && cp <= 0x200F { return true }
            if cp >= 0x2028 && cp <= 0x202E { return true }
            if cp >= 0x2060 && cp <= 0x206F { return true }
            if cp >= 0xFFF9 && cp <= 0xFFFB { return true }
            if cp >= 0xE0000 && cp <= 0xE007F { return true }
            // Dígitos que no son 0-9 (ancho completo, arábigo-índicos, en círculo, volados...).
            if CharacterSet.decimalDigits.contains(scalar) && (cp < 0x30 || cp > 0x39) {
                return true
            }
            if cp == 0x00B2 || cp == 0x00B3 || cp == 0x00B9 { return true }
            if cp >= 0x2460 && cp <= 0x24FF { return true }
            if cp >= 0x1D7CE && cp <= 0x1D7FF { return true }
        }
        return false
    }

    /// Teléfono: 9 o más cifras unidas por cualquier cosa que no sea una letra,
    /// una vez quitadas las fechas y luego las horas (§5). Título y lugar juntos:
    /// un número partido entre los dos también cuenta.
    static func hasPhone(normalizedAll: String) -> Bool {
        var s = dateLikePattern.stringByReplacingMatches(
            in: normalizedAll,
            range: NSRange(normalizedAll.startIndex..., in: normalizedAll),
            withTemplate: " # ")
        s = timeLikePattern.stringByReplacingMatches(
            in: s, range: NSRange(s.startIndex..., in: s), withTemplate: " # ")
        var digits = 0
        for scalar in s.unicodeScalars {
            if scalar.value >= 0x30 && scalar.value <= 0x39 {
                digits += 1
                if digits >= 9 { return true }
            } else if CharacterSet.letters.contains(scalar) {
                digits = 0
            }
            // Cualquier otro separador (espacio, guión, barra, paréntesis) no corta el número.
        }
        return false
    }

    // MARK: Fechas: próxima vez que toca

    /// Fecha de pared ya troceada, sin zona: la agenda no conoce husos.
    struct WallDate: Equatable, Comparable {
        var year: Int
        var month: Int
        var day: Int

        static func < (lhs: WallDate, rhs: WallDate) -> Bool {
            (lhs.year, lhs.month, lhs.day) < (rhs.year, rhs.month, rhs.day)
        }

        var iso: String { String(format: "%04d-%02d-%02d", year, month, day) }

        /// Días desde 1970-01-01 (algoritmo civil de Hinnant, sin Calendar ni zona).
        var epochDays: Int {
            let y = month <= 2 ? year - 1 : year
            let era = (y >= 0 ? y : y - 399) / 400
            let yoe = y - era * 400
            let mp = month > 2 ? month - 3 : month + 9
            let doy = (153 * mp + 2) / 5 + day - 1
            let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
            return era * 146097 + doe - 719468
        }

        static func fromEpochDays(_ days: Int) -> WallDate {
            let z = days + 719468
            let era = (z >= 0 ? z : z - 146096) / 146097
            let doe = z - era * 146097
            let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
            let y = yoe + era * 400
            let doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
            let mp = (5 * doy + 2) / 153
            let day = doy - (153 * mp + 2) / 5 + 1
            let month = mp < 10 ? mp + 3 : mp - 9
            return WallDate(year: month <= 2 ? y + 1 : y, month: month, day: day)
        }
    }

    static func parseDate(_ iso: String) -> WallDate? {
        let parts = iso.trimmingCharacters(in: .whitespacesAndNewlines)
            .split(separator: "-", omittingEmptySubsequences: false)
        guard parts.count == 3, parts[0].count == 4, parts[1].count == 2, parts[2].count == 2,
              let year = Int(parts[0]), let month = Int(parts[1]), let day = Int(parts[2]),
              (1...12).contains(month) else { return nil }
        let date = WallDate(year: year, month: month, day: day)
        // Ida y vuelta: caza 2026-02-30 y compañía sin tabla de meses.
        guard day >= 1, WallDate.fromEpochDays(date.epochDays) == date else { return nil }
        return date
    }

    /// Fecha ISO de la próxima vez que toca (hoy incluido), o nil si ya pasó y no se repite.
    static func nextOccurrenceIso(_ event: Event, todayIso: String) -> String? {
        guard let start = parseDate(event.dateIso), let today = parseDate(todayIso) else {
            return nil
        }
        if start >= today { return event.dateIso }
        if event.repeatKind == "weekly" {
            let days = today.epochDays - start.epochDays
            let add = ((days + 6) / 7) * 7
            return WallDate.fromEpochDays(start.epochDays + add).iso
        }
        if event.repeatKind == "yearly" {
            var candidate = yearlyOn(start, year: today.year)
            if candidate < today { candidate = yearlyOn(start, year: today.year + 1) }
            return candidate.iso
        }
        return nil
    }

    /// Un 29 de febrero cae el 28 en los años sin él (§3).
    private static func yearlyOn(_ start: WallDate, year: Int) -> WallDate {
        let first = WallDate(year: year, month: start.month, day: 1)
        let nextMonth = start.month == 12
            ? WallDate(year: year + 1, month: 1, day: 1)
            : WallDate(year: year, month: start.month + 1, day: 1)
        let length = nextMonth.epochDays - first.epochDays
        return WallDate(year: year, month: start.month, day: min(start.day, length))
    }

    /// «Hoy · 10:00», «Mañana», «sábado 20 dic · 10:00» (sin hora = todo el día).
    static func whenLabel(_ event: Event, todayIso: String) -> String {
        let next = nextOccurrenceIso(event, todayIso: todayIso)
        let dateIso = next ?? event.dateIso
        let day: String
        if let date = parseDate(dateIso), let today = parseDate(todayIso) {
            if date == today {
                day = "Hoy"
            } else if date.epochDays == today.epochDays + 1 {
                day = "Mañana"
            } else {
                // 1970-01-01 fue jueves; de ahí el desplazamiento.
                let weekdays = ["jueves", "viernes", "sábado", "domingo",
                                "lunes", "martes", "miércoles"]
                let months = ["ene", "feb", "mar", "abr", "may", "jun",
                              "jul", "ago", "sep", "oct", "nov", "dic"]
                let weekday = weekdays[((date.epochDays % 7) + 7) % 7]
                day = "\(weekday) \(date.day) \(months[date.month - 1])"
            }
        } else {
            day = dateIso
        }
        let time = (event.timeHm?.isEmpty ?? true) ? "" : " · \(event.timeHm ?? "")"
        let repeatSuffix = event.repeatKind == "weekly" ? " · cada semana"
            : event.repeatKind == "yearly" ? " · cada año" : ""
        let past = next == nil ? " · ya pasó" : ""
        return day + time + repeatSuffix + past
    }

    /// Próximas primero (por próxima vez y hora); las ya pasadas, al final.
    static func sortedForFamily(_ events: [Event], todayIso: String) -> [Event] {
        events.sorted { a, b in
            let nextA = nextOccurrenceIso(a, todayIso: todayIso) ?? "9999-12-31"
            let nextB = nextOccurrenceIso(b, todayIso: todayIso) ?? "9999-12-31"
            if nextA != nextB { return nextA < nextB }
            let timeA = a.timeHm ?? ""
            let timeB = b.timeHm ?? ""
            if timeA != timeB { return timeA < timeB }
            return a.title.lowercased() < b.title.lowercased()
        }
    }

    // MARK: Estado para la familia (acks y refusals, docs/AGENDA.md §4)

    /// Una línea honesta: confirmado solo si su móvil lo confirmó (nunca se
    /// infiere de que sonó o se abrió); refusal solo si es de esta versión.
    static func statusLabel(_ event: Event, ack: Ack?, refusal: Refusal?,
                            todayIso: String) -> String {
        if let refusal, refusal.versionAt != 0, refusal.versionAt == event.versionAt {
            switch refusal.reason {
            case "invalid":
                return "Su móvil no pudo leerla. Vuelve a guardarla."
            case "older":
                return "Su móvil ya vio una versión más nueva y no aceptó esta. "
                    + "Si esta es la buena, vuelve a guardarla; si no, bórrala."
            case "deleted":
                return "Su móvil no la aceptó porque ya la tenía borrada. "
                    + "Bórrala de aquí, o guárdala otra vez si quieres que se la recuerde."
            case "deletion":
                return "Su móvil no aceptó el borrado."
            default:
                return "Su móvil no aceptó esta cita. Vuelve a guardarla."
            }
        }
        if let ack, !ack.confirmedAt.isEmpty {
            let how = ack.confirmMethod == "voice" ? "por voz" : "tocando"
            let at = hhmmOf(ack.confirmedAt)
            return "Confirmado que lo ha entendido (\(how)\(at.isEmpty ? "" : ", \(at)"))."
        }
        if let ack, !ack.seenAt.isEmpty {
            return "Abrió la tarjeta, pero aún no lo ha confirmado."
        }
        if let ack, !ack.spokenAt.isEmpty {
            return "Se lo ha dicho en voz alta; aún sin confirmar."
        }
        if let ack, !ack.sameDayAt.isEmpty || !ack.dayBeforeAt.isEmpty {
            return "Su móvil ya le ha avisado; aún sin confirmar."
        }
        if nextOccurrenceIso(event, todayIso: todayIso) == nil {
            return "Ya pasó y no consta confirmación."
        }
        if event.remindDayBefore && event.remindSameDay {
            return "Se le avisará la víspera y el mismo día."
        }
        if event.remindDayBefore { return "Se le avisará la víspera." }
        if event.remindSameDay { return "Se le avisará el mismo día." }
        return "Sin avisos: solo saldrá en su agenda."
    }

    /// HH:MM de un timestamptz ISO tal como lo devuelve PostgREST, o "".
    static func hhmmOf(_ timestamp: String) -> String {
        guard let t = timestamp.firstIndex(of: "T") else { return "" }
        let rest = timestamp[timestamp.index(after: t)...]
        guard rest.count >= 5 else { return "" }
        let hm = String(rest.prefix(5))
        return isValidTimeHm(hm) ? hm : ""
    }

    static func isValidTimeHm(_ hm: String) -> Bool {
        let parts = hm.split(separator: ":", omittingEmptySubsequences: false)
        guard parts.count == 2, parts[0].count == 2, parts[1].count == 2,
              let hour = Int(parts[0]), let minute = Int(parts[1]) else { return false }
        return (0...23).contains(hour) && (0...59).contains(minute)
    }

    // MARK: Escrituras (docs/AGENDA.md §4): cuerpos y rutas

    /// Cuerpo completo de crear/cambiar: todas las columnas de §3 menos active
    /// y las que pone la base. Falla cerrado si el texto o el id no valen: nada
    /// de eso debe llegar a la nube para que lo rechace sin explicación.
    static func eventPayload(_ event: Event, versionAt: Int64) throws -> [String: Any] {
        if let problem = textProblem(title: event.title, place: event.place) {
            throw AgendaProblem(message: problem)
        }
        guard idBoundTo(elderId: event.elderId, id: event.id) else {
            throw AgendaProblem(message: "id no atado a su mayor")
        }
        guard parseDate(event.dateIso) != nil else {
            throw AgendaProblem(message: "fecha no válida")
        }
        if let timeHm = event.timeHm, !isValidTimeHm(timeHm) {
            throw AgendaProblem(message: "hora no válida")
        }
        guard repeats.contains(event.repeatKind) else {
            throw AgendaProblem(message: "repetición no válida")
        }
        guard leadChoices.contains(event.leadMinutes) else {
            throw AgendaProblem(message: "antelación no válida")
        }
        return [
            "id": event.id,
            "elder_id": event.elderId,
            "title": event.title.trimmingCharacters(in: .whitespacesAndNewlines),
            "place": event.place.trimmingCharacters(in: .whitespacesAndNewlines),
            "event_date": event.dateIso,
            "event_time": event.timeHm.map { $0 as Any } ?? NSNull(),
            "repeat": event.repeatKind,
            "remind_day_before": event.remindDayBefore,
            "remind_same_day": event.remindSameDay,
            "lead_minutes": event.leadMinutes,
            "version_at": NSNumber(value: versionAt),
        ]
    }

    /// Borrar = tombstone con versión nueva; el contenido lo conserva la base.
    static func deletePayload(versionAt: Int64) -> [String: Any] {
        ["active": false, "version_at": NSNumber(value: versionAt)]
    }

    static func createPath() -> String { "elder_events?on_conflict=id" }

    static let createPrefer = "resolution=ignore-duplicates,return=representation"

    /// PATCH condicionado a la fila leída: cero filas = cambió antes en la nube.
    static func patchPath(eventId: String, updatedAtRead: String) -> String {
        var path = "elder_events?id=eq.\(eventId)"
        if !updatedAtRead.isEmpty {
            let allowed = CharacterSet(
                charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
            path += "&updated_at=eq."
                + (updatedAtRead.addingPercentEncoding(withAllowedCharacters: allowed)
                    ?? updatedAtRead)
        }
        return path
    }

    /// HH:MM de un event_time de PostgREST («10:00:00»), o nil si es todo el día.
    static func timeHmFromRow(_ eventTime: String?) -> String? {
        guard let eventTime, !eventTime.isEmpty, eventTime != "null" else { return nil }
        let hm = String(eventTime.prefix(5))
        return isValidTimeHm(hm) ? hm : nil
    }
}
