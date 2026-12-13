import Foundation

/*
 * Adaptado del proyecto de origen v0.3.0 (commit 0f4425b) bajo licencia
 * MIT; atribución completa en NOTICE y LICENSES/ en la raíz del repo.
 * Adaptado a LazarilloOs. Espejo del MedTimes de familia Android: mismas
 * reglas y mismos textos, para que una medicina a varias horas valga
 * igual venga del iPhone o del Android de la familia.
 */

/// Reglas de una medicina a varias horas del día. Cada hora es su propia
/// fila `elder_reminders` con el mismo título; su móvil suena y confirma
/// cada fila por separado. Puro (sin SwiftUI): se prueba en
/// MedTimesTests. Quien pinta es RemindersTab y quien habla con la nube,
/// FamilyStore. Ninguna lista de entrada se modifica.
enum MedTimes {
    /// Máximo de horas de una medicina en total (una fila cada una),
    /// contando las filas que ya tenga.
    static let maxTimes = 6
    /// La hora de un aviso en ayunas es la del análisis: lleva una sola.
    static let fastingMaxTimes = 1
    /// Hora de un aviso nuevo, y de un texto que no es una hora.
    static let defaultTime = "09:00"
    /// «Añadir otra hora» sugiere primero esta hora, luego las siguientes
    /// horas en punto que quepan.
    static let firstExtraHour = 12
    /// Mínimo entre dos tomas de una medicina. Su móvil enseña una toma
    /// sin alarma desde 30 min antes hasta 90 min después de su hora
    /// (ReminderScheduler del kiosco), así que dos tomas más seguidas
    /// podrían salir una justo detrás de otra.
    static let minGapMin = 120

    private static let hoursPerDay = 24
    private static let minutesPerHour = 60
    private static let minutesPerDay = hoursPerDay * minutesPerHour
    private static let defaultHour = 9
    /// atTimes/ofTimes dicen «la 01:00» (una en punto) y «las» en el resto.
    private static let singularHour = 1

    /// Una opción rápida del editor: una comida y su hora habitual.
    struct Meal: Equatable {
        let label: String
        let timeHm: String
    }

    /// Las opciones rápidas, en orden del día. Cada hora se puede cambiar
    /// en el editor.
    static let meals: [Meal] = [
        Meal(label: "Desayuno", timeHm: "09:00"),
        Meal(label: "Comida", timeHm: "14:00"),
        Meal(label: "Cena", timeHm: "21:00"),
    ]

    /// Lo que las reglas necesitan de un aviso que ya está en la lista.
    struct Row: Equatable {
        let id: String
        let title: String
        let timeHm: String

        init(id: String, title: String, timeHm: String) {
            self.id = id
            self.title = title
            self.timeHm = timeHm
        }
    }

    // MARK: Horas

    /// "HH:mm" → (h, m); defaultTime cuando el texto no es una hora.
    static func parse(_ hm: String?) -> (h: Int, m: Int) {
        var h = defaultHour
        var m = 0
        if let hm {
            let parts = hm.trimmingCharacters(in: .whitespacesAndNewlines)
                .split(separator: ":", omittingEmptySubsequences: false)
            var parsed: [Int] = []
            var ok = !parts.isEmpty
            for part in parts.prefix(2) {
                let text = part.trimmingCharacters(in: .whitespacesAndNewlines)
                if let value = Int(text) {
                    parsed.append(value)
                } else {
                    ok = false
                    break
                }
            }
            if ok {
                if !parsed.isEmpty { h = parsed[0] }
                if parsed.count > 1 { m = parsed[1] }
            } else {
                h = defaultHour
                m = 0
            }
        }
        if h < 0 || h >= hoursPerDay { h = defaultHour }
        if m < 0 || m >= minutesPerHour { m = 0 }
        return (h, m)
    }

    static func format(_ h: Int, _ m: Int) -> String {
        String(format: "%02d:%02d", h, m)
    }

    /// Siempre "HH:mm" (con ceros, 24 h), para que las horas ordenen como
    /// texto: "9:5" → "09:05".
    static func normalize(_ hm: String?) -> String {
        let t = parse(hm)
        return format(t.h, t.m)
    }

    /// Normalizadas, sin repetidas, en orden del día.
    static func sortedUnique(_ times: [String]?) -> [String] {
        guard let times else { return [] }
        var out: [String] = []
        for t in times {
            let n = normalize(t)
            if !out.contains(n) { out.append(n) }
        }
        return out.sorted()
    }

    /// True cuando la lista lleva dos veces la misma hora ("9:00" y
    /// "09:00" cuentan como la misma).
    static func hasRepeats(_ times: [String]?) -> Bool {
        guard let times else { return false }
        return sortedUnique(times).count < times.count
    }

    /// Si cabe una hora más.
    static func canAddTime(count: Int, fasting: Bool) -> Bool {
        count < limit(fasting: fasting)
    }

    static func limit(fasting: Bool) -> Int {
        fasting ? fastingMaxTimes : maxTimes
    }

    /// Minutos desde medianoche de "HH:mm".
    static func minutesOf(_ hm: String?) -> Int {
        let t = parse(hm)
        return t.h * minutesPerHour + t.m
    }

    /// Minutos entre dos horas del día, por el camino corto que cruza
    /// medianoche (23:30 a 00:30 = 60).
    static func gapMinutes(_ a: String, _ b: String) -> Int {
        let d = abs(minutesOf(a) - minutesOf(b))
        return min(d, minutesPerDay - d)
    }

    /// La primera hora en punto desde firstExtraHour (dando la vuelta a
    /// medianoche) al menos minGapMin de cada hora ocupada; si no hay
    /// ninguna, la mitad del tramo más largo entre dos de ellas.
    static func suggestedExtraTime(taken: [String]) -> String {
        let used = sortedUnique(taken)
        for i in 0..<hoursPerDay {
            let t = format((firstExtraHour + i) % hoursPerDay, 0)
            if farFromAll(t, used) { return t }
        }
        return middleOfLongestGap(used)
    }

    private static func farFromAll(_ t: String, _ times: [String]) -> Bool {
        for o in times where gapMinutes(t, o) < minGapMin { return false }
        return true
    }

    /// Mitad del tramo más largo entre horas seguidas (también cruzando
    /// medianoche).
    private static func middleOfLongestGap(_ sorted: [String]) -> String {
        if sorted.isEmpty { return format(firstExtraHour, 0) }
        var bestStart = 0
        var bestLength = -1
        for i in sorted.indices {
            let start = minutesOf(sorted[i])
            let end = i + 1 < sorted.count
                ? minutesOf(sorted[i + 1])
                : minutesOf(sorted[0]) + minutesPerDay
            if end - start > bestLength {
                bestLength = end - start
                bestStart = start
            }
        }
        let mid = (bestStart + bestLength / 2) % minutesPerDay
        return format(mid / minutesPerHour, mid % minutesPerHour)
    }

    /// Dos horas, ordenadas, una de ellas de `mine`, a menos de
    /// minGapMin (la otra de `mine` o de `others`); vacío si no hay.
    /// Las horas iguales quedan para los controles de repetida y choque.
    static func tooClose(mine: [String], others: [String]) -> [String] {
        let a = sortedUnique(mine)
        var all = a
        for o in sortedUnique(others) where !all.contains(o) { all.append(o) }
        all.sort()
        for t in a {
            for o in all where o != t {
                if gapMinutes(t, o) < minGapMin {
                    return [t, o].sorted()
                }
            }
        }
        return []
    }

    // MARK: Misma medicina

    /// Título comparado sin mayúsculas, espacios de fuera ni espacios
    /// repetidos dentro. Cuenta cualquier espacio Unicode (también el
    /// de no separación), como Character.isWhitespace en el iPhone.
    static func titleKey(_ title: String?) -> String {
        guard let title else { return "" }
        var out = ""
        var gap = false
        for ch in title {
            if ch.isWhitespace {
                gap = !out.isEmpty
                continue
            }
            if gap { out.append(" ") }
            gap = false
            out.append(ch)
        }
        return out.lowercased()
    }

    static func sameMedicine(_ a: String, _ b: String) -> Bool {
        let ka = titleKey(a)
        return !ka.isEmpty && ka == titleKey(b)
    }

    /// Las horas de `times` a las que otra fila (cualquier id menos
    /// ignoreId) ya lleva este título, ordenadas. Guardar ahí haría que
    /// su móvil sonara dos veces por la misma toma.
    static func clashes(rows: [Row], title: String, times: [String],
                        ignoreId: String?) -> [String] {
        let wanted = sortedUnique(times)
        var out: [String] = []
        for r in rows {
            if let ignoreId, ignoreId == r.id { continue }
            if !sameMedicine(r.title, title) { continue }
            let t = normalize(r.timeHm)
            if wanted.contains(t) && !out.contains(t) { out.append(t) }
        }
        return out.sorted()
    }

    /// Las horas de las demás filas (cualquier id menos ignoreId) con
    /// este título, ordenadas y sin repetidas.
    static func timesOf(rows: [Row], title: String, ignoreId: String?) -> [String] {
        var out: [String] = []
        for r in rows {
            if let ignoreId, ignoreId == r.id { continue }
            if sameMedicine(r.title, title) { out.append(r.timeHm) }
        }
        return sortedUnique(out)
    }

    /// La fila con este id, o nil.
    static func find(rows: [Row], id: String?) -> Row? {
        guard let id else { return nil }
        return rows.first { $0.id == id }
    }

    /// Las demás horas de la misma medicina que `row`, ordenadas y sin
    /// su propia hora.
    static func otherTimes(rows: [Row], row: Row) -> [String] {
        var out: [String] = []
        let own = normalize(row.timeHm)
        for r in rows {
            if r.id == row.id || !sameMedicine(r.title, row.title) { continue }
            let t = normalize(r.timeHm)
            if t != own && !out.contains(t) { out.append(t) }
        }
        return out.sorted()
    }

    /// `rows` con `row` en el sitio de la de su id (añadida si no hay).
    static func withRow(rows: [Row], row: Row) -> [Row] {
        var out: [Row] = []
        var replaced = false
        for r in rows {
            if r.id == row.id {
                out.append(row)
                replaced = true
            } else {
                out.append(r)
            }
        }
        if !replaced { out.append(row) }
        return out
    }

    // MARK: Qué decir a la familia

    /// Por qué estas filas no se pueden guardar, en español, o nil si
    /// sí. title y times son lo que lleva el editor; ignoreId es la
    /// fila que se edita (nil para filas nuevas).
    static func saveProblem(rows: [Row], title: String, times: [String],
                            fasting: Bool, ignoreId: String?) -> String? {
        if titleKey(title).isEmpty { return "Escribe qué tiene que tomar." }
        if times.isEmpty { return "Elige al menos una hora." }
        if hasRepeats(times) { return "Has puesto dos veces la misma hora. Quita una." }
        if fasting && times.count > fastingMaxTimes {
            return "Un aviso en ayunas lleva una sola hora: la del análisis. Deja solo esa."
        }
        if times.count > maxTimes { return "Como mucho \(maxTimes) horas por medicina." }
        let clash = clashes(rows: rows, title: title, times: times, ignoreId: ignoreId)
        if !clash.isEmpty {
            return "«\(trimmed(title))» ya suena \(atTimes(clash)). "
                + "Quita esa hora para no avisarle dos veces."
        }
        let others = timesOf(rows: rows, title: title, ignoreId: ignoreId)
        if !fasting && others.count + times.count > maxTimes {
            return tooMany(title: title, others: others)
        }
        let close = tooClose(mine: times, others: others)
        if !close.isEmpty { return tooCloseText(title: title, pair: close) }
        return nil
    }

    /// Por qué una fila que ya existe no se puede guardar con estos
    /// campos, o nil. Solo se mira lo que la edición cambia: una fila
    /// cuyo título y hora quedan como están se guarda aunque otro
    /// aparato ya dejara un duplicado o una hora pegada a ella.
    static func editProblem(rows: [Row], id: String, title: String,
                            time: String, fasting: Bool) -> String? {
        let before = find(rows: rows, id: id)
        let same = before != nil && !titleKey(title).isEmpty
            && titleKey(before?.title) == titleKey(title)
            && normalize(before?.timeHm) == normalize(time)
        if same { return nil }
        return saveProblem(rows: rows, title: title, times: [time],
                           fasting: fasting, ignoreId: id)
    }

    private static func tooMany(title: String, others: [String]) -> String {
        "«\(trimmed(title))» ya suena \(atTimes(others)). "
            + "Como mucho \(maxTimes) horas por medicina."
    }

    private static func tooCloseText(title: String, pair: [String]) -> String {
        "«\(trimmed(title))» \(atTimes(pair)) son dos tomas demasiado seguidas. "
            + "Deja al menos \(minGapMin / minutesPerHour) horas entre una y otra: "
            + "su móvil enseña cada aviso desde media hora antes hasta hora y media "
            + "después, y se podrían juntar."
    }

    /// Por qué `title` no se puede copiar a `time`, en español, o nil.
    static func copyProblem(rows: [Row], title: String, time: String,
                            fasting: Bool) -> String? {
        if fasting {
            return "Un aviso en ayunas lleva una sola hora: la del análisis. No se copia."
        }
        let one = [normalize(time)]
        let clash = clashes(rows: rows, title: title, times: one, ignoreId: nil)
        if !clash.isEmpty {
            return "«\(trimmed(title))» ya suena \(atTimes(clash)). Elige otra hora."
        }
        let others = timesOf(rows: rows, title: title, ignoreId: nil)
        if others.count + 1 > maxTimes { return tooMany(title: title, others: others) }
        let close = tooClose(mine: one, others: others)
        if !close.isEmpty { return tooCloseText(title: title, pair: close) }
        return nil
    }

    /// "a las 09:00", "a la 01:30", "a las 09:00 y 14:00",
    /// "a las 09:00, 14:00 y 21:00".
    static func atTimes(_ times: [String]) -> String {
        let t = sortedUnique(times)
        if t.isEmpty { return "" }
        return (singular(t) ? "a la " : "a las ") + joinTimes(t)
    }

    /// "de las 09:00", "de la 01:30", "de las 14:00 y 21:00".
    static func ofTimes(_ times: [String]) -> String {
        let t = sortedUnique(times)
        if t.isEmpty { return "" }
        return (singular(t) ? "de la " : "de las ") + joinTimes(t)
    }

    private static func singular(_ sorted: [String]) -> Bool {
        sorted.count == 1 && parse(sorted[0]).h == singularHour
    }

    /// "09:00", "09:00 y 14:00", "09:00, 14:00 y 21:00".
    static func joinTimes(_ times: [String]) -> String {
        var out = ""
        for i in times.indices {
            if i > 0 { out += i == times.count - 1 ? " y " : ", " }
            out += times[i]
        }
        return out
    }

    /// Pie bajo una fila cuya medicina también suena a otras horas;
    /// "" cuando no.
    static func alsoAtCaption(_ otherTimes: [String]) -> String {
        if otherTimes.isEmpty { return "" }
        return "También \(atTimes(otherTimes))"
    }

    /// Lo que lee la familia cuando las filas se guardan, antes de la
    /// parte de la nube del mensaje.
    static func savedWhat(title: String, times: [String]) -> String {
        let t = sortedUnique(times)
        if t.count == 1 { return "Aviso \(ofTimes(t)) guardado" }
        return "\(t.count) avisos de «\(trimmed(title))» guardados (\(joinTimes(t)))"
    }

    /// Lo que lee la familia cuando una copia se guarda, antes de la
    /// parte de la nube del mensaje.
    static func copiedWhat(time: String) -> String {
        "Aviso copiado \(atTimes([time]))"
    }

    /// La parte del mensaje que dice qué filas guardadas no cogió la
    /// nube: todas ("la nube no lo aceptó") o solo algunas ("no llegó
    /// a la nube el aviso de las 21:00").
    static func failedPart(failedTimes: [String], total: Int) -> String {
        let t = sortedUnique(failedTimes)
        if t.isEmpty || t.count >= total { return "la nube no lo aceptó" }
        if t.count == 1 { return "no llegó a la nube el aviso \(ofTimes(t))" }
        return "no llegaron a la nube los avisos \(ofTimes(t))"
    }

    private static func trimmed(_ title: String) -> String {
        title.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
