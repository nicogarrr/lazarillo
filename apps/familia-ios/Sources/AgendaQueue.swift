import Foundation

/*
 * Adaptado del proyecto de origen v0.3.0 (commit 0f4425b) bajo licencia
 * MIT; atribución completa en NOTICE y LICENSES/ en la raíz del repo.
 * Adaptado a LazarilloOs: cola offline de la agenda de familia
 * (docs/AGENDA.md §4), espejo del AgendaQueue de familia Android.
 */

/// Cola offline de la agenda de familia (docs/AGENDA.md §4): cambios que
/// la nube aún no ha aceptado. Núcleo puro, sin SwiftUI ni red: quien
/// persiste y quien habla con la nube es FamilyStore, quien pinta es
/// AgendaTab. Se prueba en AgendaQueueTests, con los mismos vectores que
/// AgendaQueueTest (Android).
///
/// Reglas que este núcleo garantiza:
/// - Un cambio pendiente nunca se presenta como guardado: las etiquetas
///   dicen que aún no está en la nube y que su móvil no lo ve.
/// - Cambiar/borrar se prepara al pulsar, con su versión monótona y la
///   condición del updated_at leído; al volver la red se manda tal cual.
/// - Editar un cambio que aún no se ha intentado mandar lo fusiona
///   (misma condición, versión mayor). Editar uno que ya se intentó y
///   cuya respuesta se perdió encadena un cambio nuevo detrás:
///   fusionarlo fingiría que la nube tiene el contenido nuevo cuando
///   puede tener el anterior.
/// - Borrar una cita cuya creación pendiente nunca se intentó
///   simplemente descarta la creación; si la creación pudo llegar, el
///   borrado se encadena.
/// - Rechazada por la nube (códigos 22…, 23…, 42501, 54000) sale de
///   pendientes con aviso y no se reintenta sola. Sin red, sin la
///   migración 023 (404 PGRST205), 429 o 5xx se queda pendiente.
enum AgendaQueue {
    /// Tope de cambios pendientes: más que esto no se encola (y se dice).
    static let maxPending = 100

    enum Kind: String, Equatable {
        case create = "CREATE"
        case update = "UPDATE"
        case delete = "DELETE"
    }

    /// Qué pasó con un intento de envío, según la respuesta de la nube.
    enum Verdict: Equatable {
        /// La nube lo aceptó (o ya lo tenía con esta versión): sale.
        case done
        /// Sin respuesta (sin red): se queda y se para el resto.
        case keepOffline
        /// La nube no tiene la 023 todavía: se queda para cuando esté.
        case keepUnavailable
        /// Error pasajero (429/5xx, sesión): se queda, sin avisar aún.
        case keepRetry
        /// La nube lo rechazó: sale de pendientes y se avisa.
        case rejected
    }

    /// Un cambio pendiente de enviar.
    struct Op: Identifiable, Equatable {
        var opId = ""
        var kind: Kind = .create
        /// Contenido completo (en delete, el último conocido).
        var event = AgendaCore.Event()
        /// Versión preparada al pulsar; se manda tal cual.
        var versionAt: Int64 = 0
        /// updated_at leído de la nube: condición del PATCH. Vacío en
        /// create y en cambios encadenados tras otro pendiente (se
        /// resuelve al enviar comprobando baseVersionAt).
        var baseUpdatedAt = ""
        /// Versión de la fila sobre la que se preparó (0 en create).
        var baseVersionAt: Int64 = 0
        var queuedAtMs: Int64 = 0
        /// Ya se intentó mandar y la respuesta pudo perderse.
        var attempted = false
        /// Versión del último intento (reconocer nuestra escritura).
        var attemptedVersionAt: Int64 = 0
        /// Ya se le dijo a la familia que quedó pendiente.
        var announcedPending = false

        var id: String { opId }
    }

    /// Aviso que queda hasta que la familia lo lee: conflicto/rechazo.
    struct Notice: Identifiable, Equatable {
        var noticeId = ""
        var elderId = ""
        var eventId = ""
        var title = ""
        var message = ""
        var atMs: Int64 = 0

        var id: String { noticeId }
    }

    enum EnqueueAction: Equatable {
        case queued
        /// Se fusionó con el pendiente que aún no se había intentado.
        case coalesced
        /// Quedó encadenado detrás de un pendiente ya intentado.
        case chained
        /// Borrar una creación nunca intentada: nada que mandar.
        case droppedCreate
        /// Ya había un borrado pendiente: no se duplica.
        case alreadyDeleting
        /// Cola llena: no se encoló nada.
        case full
    }

    struct EnqueueResult: Equatable {
        let action: EnqueueAction
        /// El op resultante, o nil si no queda ninguno.
        let op: Op?
    }

    // MARK: Encolar (fusionar / encadenar)

    /// Apunta un crear/cambiar. `isNew` solo es true para una cita que
    /// no existe ni en la nube ni en la cola; editar una creación
    /// pendiente entra con isNew=false y el id ya asignado.
    /// `knownVersionAt` es el mayor version_at conocido fuera de la
    /// cola (nube y refusal, §4). `inFlightOpIds` cuentan como
    /// intentados.
    static func enqueueSave(queue: inout [Op], draft: AgendaCore.Event,
                            isNew: Bool, nowMs: Int64,
                            knownVersionAt: Int64,
                            inFlightOpIds: [String],
                            newOpId: String) -> EnqueueResult {
        let last = lastFor(queue, eventId: draft.id)
        if !isNew, let last, last.kind != .delete, !last.attempted,
           !inFlight(inFlightOpIds, last),
           let index = queue.firstIndex(where: { $0.opId == last.opId }) {
            // Aún no se ha intentado: el contenido nuevo sustituye al
            // pendiente, con la misma condición y versión mayor.
            queue[index].event = draft
            queue[index].versionAt = AgendaCore.nextVersion(
                nowMs: nowMs,
                previousVersionAt: max(last.versionAt, knownVersionAt))
            queue[index].queuedAtMs = nowMs
            return EnqueueResult(action: .coalesced, op: queue[index])
        }
        if queue.count >= maxPending {
            return EnqueueResult(action: .full, op: nil)
        }
        var op = Op()
        op.opId = newOpId
        op.event = draft
        op.queuedAtMs = nowMs
        var previous = knownVersionAt
        if let last { previous = max(previous, last.versionAt) }
        if isNew && last == nil {
            op.kind = .create
            op.baseUpdatedAt = ""
            op.baseVersionAt = 0
        } else if let last, last.kind != .delete,
                  last.attempted || inFlight(inFlightOpIds, last) {
            // Encadenado: se aplica sobre lo que deje el pendiente
            // anterior, comprobando su versión al enviar.
            op.kind = .update
            op.baseUpdatedAt = ""
            op.baseVersionAt = last.versionAt
        } else {
            op.kind = .update
            op.baseUpdatedAt = draft.updatedAt
            op.baseVersionAt = draft.versionAt
            previous = max(previous, draft.versionAt)
        }
        op.versionAt = AgendaCore.nextVersion(nowMs: nowMs,
                                              previousVersionAt: previous)
        queue.append(op)
        let chained = op.kind == .update && op.baseUpdatedAt.isEmpty
            && last != nil
        return EnqueueResult(action: chained ? .chained : .queued, op: op)
    }

    /// Apunta un borrado preparado al pulsar «Borrar» (§4): tombstone
    /// con versión nueva y la condición del updated_at leído.
    static func enqueueDelete(queue: inout [Op],
                              event: AgendaCore.Event, nowMs: Int64,
                              knownVersionAt: Int64,
                              inFlightOpIds: [String],
                              newOpId: String) -> EnqueueResult {
        let last = lastFor(queue, eventId: event.id)
        if let last, last.kind == .delete {
            return EnqueueResult(action: .alreadyDeleting, op: last)
        }
        if let last, last.kind == .create, !last.attempted,
           !inFlight(inFlightOpIds, last) {
            // Nunca salió de este iPhone: descartarla es el borrado.
            queue.removeAll { $0.opId == last.opId }
            return EnqueueResult(action: .droppedCreate, op: nil)
        }
        if let last, last.kind == .update, !last.attempted,
           !inFlight(inFlightOpIds, last),
           let index = queue.firstIndex(where: { $0.opId == last.opId }) {
            // El cambio pendiente no llegó a intentarse: el borrado lo
            // sustituye con su misma condición.
            var op = Op()
            op.opId = last.opId
            op.kind = .delete
            op.event = event
            op.baseUpdatedAt = last.baseUpdatedAt
            op.baseVersionAt = last.baseVersionAt
            op.queuedAtMs = nowMs
            op.versionAt = AgendaCore.nextVersion(
                nowMs: nowMs,
                previousVersionAt: max(last.versionAt, knownVersionAt))
            queue[index] = op
            return EnqueueResult(action: .coalesced, op: op)
        }
        if queue.count >= maxPending {
            return EnqueueResult(action: .full, op: nil)
        }
        var op = Op()
        op.opId = newOpId
        op.kind = .delete
        op.event = event
        op.queuedAtMs = nowMs
        var previous = max(knownVersionAt, event.versionAt)
        if let last {
            // Encadenado tras una creación/cambio que pudo llegar.
            op.baseUpdatedAt = ""
            op.baseVersionAt = last.versionAt
            previous = max(previous, last.versionAt)
        } else {
            op.baseUpdatedAt = event.updatedAt
            op.baseVersionAt = event.versionAt
        }
        op.versionAt = AgendaCore.nextVersion(nowMs: nowMs,
                                              previousVersionAt: previous)
        queue.append(op)
        return EnqueueResult(action: last != nil ? .chained : .queued,
                             op: op)
    }

    private static func inFlight(_ ids: [String], _ op: Op) -> Bool {
        ids.contains(op.opId)
    }

    /// Último op pendiente de esta cita, o nil.
    static func lastFor(_ queue: [Op], eventId: String) -> Op? {
        queue.last { $0.event.id == eventId }
    }

    static func forElder(_ queue: [Op], elderId: String) -> [Op] {
        queue.filter { $0.event.elderId == elderId }
    }

    /// Mayor version_at pendiente de esta cita (0 si no hay ninguno).
    static func pendingVersionFor(_ queue: [Op], eventId: String) -> Int64 {
        queue.filter { $0.event.id == eventId }
            .map(\.versionAt).max() ?? 0
    }

    // MARK: Clasificar la respuesta de la nube (§4)

    /// Código de error de PostgREST/Postgres del cuerpo, o "".
    static func errorCode(_ body: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #""code"\s*:\s*"([^"]+)""#),
              let match = regex.firstMatch(
                in: body, range: NSRange(body.startIndex..., in: body)),
              match.numberOfRanges > 1,
              let range = Range(match.range(at: 1), in: body)
        else { return "" }
        return String(body[range]).trimmingCharacters(
            in: .whitespacesAndNewlines)
    }

    /// ¿Es un rechazo definitivo de la nube (§4: 22…, 23…, 42501, 54000)?
    static func isRejectionCode(_ code: String) -> Bool {
        if code.isEmpty { return false }
        return code.hasPrefix("22") || code.hasPrefix("23")
            || code == "42501" || code == "54000"
    }

    /// Qué hacer con el op tras una respuesta. `status` 0 = sin
    /// respuesta (sin red). El 2xx con cero filas de un PATCH no se
    /// clasifica aquí: quien envía lee la fila y decide.
    static func classify(status: Int, body: String) -> Verdict {
        if status == 0 { return .keepOffline }
        if (200..<300).contains(status) { return .done }
        let code = errorCode(body)
        if status == 404 && code == "PGRST205" { return .keepUnavailable }
        if isRejectionCode(code) { return .rejected }
        if status == 429 || status >= 500 { return .keepRetry }
        if status == 401 || status == 403 {
            // Sesión caducada o cuenta de solo lectura sin 42501:
            // puede arreglarse al volver a entrar; no se tira.
            return .keepRetry
        }
        if status == 400 || status == 409 || status == 422 {
            return .rejected
        }
        return .keepRetry
    }

    /// Motivo del rechazo en lenguaje llano, para el aviso que queda.
    /// `cloudMessage` llega como «: mensaje» o "" (como en Android).
    static func rejectionMessage(code: String, status: Int,
                                 cloudMessage: String) -> String {
        let title = "La nube no aceptó el cambio"
        if code == "54000" {
            return title + ": su agenda está llena (300 cosas). "
                + "Borra alguna cita y vuelve a apuntarla."
        }
        if code == "42501" || status == 401 || status == 403 {
            return title
                + ": solo un admin de la familia puede cambiar la agenda."
        }
        if code.hasPrefix("22") {
            return title + ": algún dato no vale para su agenda"
                + (cloudMessage.isEmpty ? "." : cloudMessage + ".")
                + " Si la hora de este móvil va adelantada, ponlo en "
                + "hora y vuelve a guardarla."
        }
        if code.hasPrefix("23") {
            return title + ": choca con una regla de su agenda"
                + (cloudMessage.isEmpty ? "." : cloudMessage + ".")
        }
        return title + " (HTTP \(status))"
            + (cloudMessage.isEmpty ? "." : cloudMessage + ".")
    }

    static func conflictMessage(_ kind: Kind) -> String {
        if kind == .delete {
            return "La cita cambió en la nube antes de que llegara el "
                + "borrado, así que no se ha borrado. Mira la versión "
                + "nueva y decide."
        }
        return "La cita cambió en la nube antes de que llegara este "
            + "cambio, así que no se ha pisado. Mira la versión nueva "
            + "y decide."
    }

    static func goneMessage(_ kind: Kind) -> String {
        if kind == .delete {
            return "La cita ya no estaba en la nube cuando llegó el borrado."
        }
        return "La cita ya no está en la nube, así que el cambio no "
            + "se ha guardado."
    }

    // MARK: Etiquetas honestas (nunca «guardado» antes de tiempo)

    static func kindLabel(_ kind: Kind) -> String {
        switch kind {
        case .create: return "Nueva cita"
        case .update: return "Cambio"
        case .delete: return "Borrado"
        }
    }

    /// Línea de estado de un op pendiente: aún no ha llegado.
    static func pendingLabel(_ op: Op) -> String {
        switch op.kind {
        case .create:
            return "Pendiente de enviar: aún no está en la nube y su "
                + "móvil no la ve."
        case .update:
            return "Cambio pendiente de enviar: su móvil aún ve la "
                + "versión anterior."
        case .delete:
            return "Borrado pendiente de enviar: su móvil aún la ve."
        }
    }

    static func queuedToast(_ kind: Kind) -> String {
        switch kind {
        case .create:
            return "Guardada en este móvil, pendiente de enviar. "
                + "Su móvil aún no la ve: se mandará al volver la "
                + "conexión."
        case .update:
            return "Cambio guardado en este móvil, pendiente de "
                + "enviar. Su móvil aún ve la versión anterior."
        case .delete:
            return "Borrado guardado en este móvil, pendiente de "
                + "enviar. Su móvil aún ve la cita."
        }
    }

    static func sentToast(_ kind: Kind) -> String {
        switch kind {
        case .create:
            return "Cita apuntada. Su móvil la recoge en unos minutos."
        case .update:
            return "Cita cambiada. Su móvil la recoge en unos minutos."
        case .delete:
            return "Cita borrada. Dejará de avisarle."
        }
    }

    // MARK: Validación al cargar de disco (falla cerrado)

    static func opLooksValid(_ op: Op) -> Bool {
        if op.opId.isEmpty { return false }
        let event = op.event
        if event.elderId.isEmpty { return false }
        if !AgendaCore.idBoundTo(elderId: event.elderId, id: event.id) {
            return false
        }
        if op.versionAt <= 0 { return false }
        if op.kind == .delete { return true }
        return (try? AgendaCore.eventPayload(event,
                                             versionAt: op.versionAt)) != nil
    }

    static func kindFromName(_ name: String) -> Kind? {
        Kind(rawValue: name.trimmingCharacters(
            in: .whitespacesAndNewlines).uppercased())
    }
}
