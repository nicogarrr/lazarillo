import Foundation

/// Confirmación y escalado de una toma (mejora LazarilloOs sobre la
/// importación de medicinas a varias horas: ver NOTICE en la raíz).
/// Espejo del MedConfirmPolicy de familia Android: mismas ventanas y
/// mismos textos. Puro, sin reloj propio: quien llama pasa minutos
/// absolutos de época, así una toma de las 23:30 escala después de
/// medianoche sin trucos de vuelta, y se prueba en
/// MedConfirmPolicyTests.
///
/// Una toma es una ocurrencia: (fila del aviso, fecha, hora prevista).
/// Confirmar la de las 09:00 nunca confirma la de las 21:00, porque
/// cada hora es su propia fila `elder_reminders` y la clave de
/// ocurrencia lleva el id de la fila y la hora prevista. El escalado es
/// un aviso por ocurrencia pasada la ventana de la familia; una
/// confirmación tardía actualiza ese mismo aviso en vez de mandar otro.
/// Un aviso en ayunas no es una toma: nunca confirma ni escala.
enum MedConfirmPolicy {
    /// Ventanas de escalado que la familia puede elegir, en minutos
    /// después de la hora prevista (migración 027).
    static let windowChoicesMin = [30, 60, 120]
    /// Ventana cuando la familia no ha elegido (o eligió algo inválido).
    static let defaultWindowMin = 60
    /// Paso de «Avísame luego» y cuántas veces cabe por toma.
    static let snoozeMin = 15
    static let maxSnoozes = 2
    /// Segundos que «Deshacer» sigue disponible tras confirmar, por el
    /// toque accidental.
    static let undoSeconds = 30

    enum State: Equatable {
        /// La hora prevista de hoy aún no ha llegado.
        case upcoming
        /// Llegó la hora, sin confirmar, aún dentro de la ventana.
        case due
        /// Pasó la ventana sin confirmar: a la familia le toca (un) aviso.
        case escalate
        /// Confirmada por el mayor, a tiempo o tarde.
        case confirmed
        /// Aviso en ayunas: no es una toma, fuera de confirmación y escalado.
        case fasting
    }

    /// Una ventana elegida, o la de por defecto si el valor no es una
    /// de las opciones ofrecidas.
    static func normalizeWindow(_ windowMin: Int) -> Int {
        windowChoicesMin.contains(windowMin) ? windowMin : defaultWindowMin
    }

    /// Estado de una ocurrencia. scheduledMin y nowMin son minutos
    /// absolutos de época (quien llama convierte «hoy a las HH:mm»);
    /// confirmed dice si esta ocurrencia se confirmó.
    static func state(scheduledMin: Int64, nowMin: Int64, confirmed: Bool,
                      fasting: Bool, windowMin: Int) -> State {
        if fasting { return .fasting }
        if confirmed { return .confirmed }
        if nowMin < scheduledMin { return .upcoming }
        return nowMin < scheduledMin + Int64(normalizeWindow(windowMin))
            ? .due : .escalate
    }

    /// True exactamente una vez por ocurrencia: cuando pasa la ventana
    /// y aún no salió ningún aviso.
    static func shouldEscalate(_ state: State, alreadyEscalated: Bool) -> Bool {
        state == .escalate && !alreadyEscalated
    }

    /// Clave de idempotencia de una ocurrencia, para que reinicios y
    /// resincronizaciones nunca dupliquen el aviso.
    static func occurrenceKey(reminderId: String, dateYmd: String,
                              timeHm: String) -> String {
        "\(reminderId)|\(dateYmd)|\(MedTimes.normalize(timeHm))"
    }

    /// Si «Avísame luego» aún se puede ofrecer para esta toma.
    static func canSnooze(snoozesUsed: Int) -> Bool {
        snoozesUsed < maxSnoozes
    }

    /// Cuándo suena otra vez el aviso tras snoozesUsed aplazamientos.
    /// El escalado sigue contando desde la hora prevista, nunca desde
    /// el último aplazamiento: aplazar no puede retrasar el aviso a la
    /// familia.
    static func nextRingMin(scheduledMin: Int64, snoozesUsed: Int) -> Int64 {
        let used = max(0, min(snoozesUsed, maxSnoozes))
        return scheduledMin + Int64(snoozeMin * used)
    }

    /// True cuando la confirmación llegó pasada la ventana: al aviso
    /// le toca una actualización.
    static func confirmedLate(scheduledMin: Int64, confirmedMin: Int64,
                              windowMin: Int) -> Bool {
        confirmedMin >= scheduledMin + Int64(normalizeWindow(windowMin))
    }

    /// El único aviso de escalado. Contenido mínimo: la medicina como
    /// la escribió la familia, y la hora.
    static func escalationText(title: String, timeHm: String) -> String {
        "Sin confirmar: \(clean(title)) de las \(MedTimes.normalize(timeHm))"
    }

    /// Actualización de ese mismo aviso cuando la toma se confirma
    /// después de escalar.
    static func confirmedLateText(title: String, timeHm: String,
                                  confirmedHm: String) -> String {
        "Confirmada a las \(MedTimes.normalize(confirmedHm)): \(clean(title)) "
            + "de las \(MedTimes.normalize(timeHm))"
    }

    private static func clean(_ title: String) -> String {
        let t = title.trimmingCharacters(in: .whitespacesAndNewlines)
        return t.isEmpty ? "Medicina" : t
    }
}
