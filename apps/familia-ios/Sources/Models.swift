import Foundation
import SwiftUI
import UIKit
import UserNotifications

// MARK: - Data

struct ElderProfile: Identifiable, Codable, Equatable {
    var id: String
    var name: String
    var age: Int
    var phone: String
    var deviceName: String
    var secretFamilyWord: String
    var showRadioTile: Bool
    var showBankTile: Bool
    var showWhatsappTile: Bool
    var autoSpeakerphone: Bool
    var blockUnknownCallers: Bool
    /// Alarms she sets herself from the DESPERTADOR button (migración 018). Optional so data
    /// saved by an older version still decodes; the *Value accessors give the cloud defaults.
    var allowElderAlarms: Bool?
    /// How many of her own alarms she may have at once (1...5).
    var maxElderAlarms: Int?
    /// Escalado de medicinas sin confirmar (migración 027, apagado por
    /// defecto). Opcional para que los datos guardados por una versión
    /// anterior sigan decodificando; el accesor da el default de la nube.
    var medEscalationEnabled: Bool?
    var doctorWindowUntil: Date?

    // Volver al inicio al apagar la pantalla y cómo abre WhatsApp (migración 017).
    // Opcionales para que los datos guardados por una versión anterior sigan
    // decodificando; los accesores *Value dan los mismos defaults que la nube.
    /// "off" | "immediate" | "delayed"
    var returnHomeMode: String?
    /// Minutos con la pantalla apagada para "delayed" (1...60).
    var returnHomeDelayMin: Int?
    /// "resume" (donde lo dejó) | "home" (siempre la lista de chats)
    var whatsappOpenMode: String?

    var returnHomeModeValue: String {
        get { returnHomeMode ?? "immediate" }
        set { returnHomeMode = newValue }
    }
    var returnHomeDelayMinValue: Int {
        get { returnHomeDelayMin ?? 5 }
        set { returnHomeDelayMin = newValue }
    }
    var whatsappOpenModeValue: String {
        get { whatsappOpenMode ?? "resume" }
        set { whatsappOpenMode = newValue }
    }

    // Perfil de simplificación (diseño v2.5, migración 007). Opcionales para que
    // los datos guardados antes de los perfiles sigan decodificando.
    var profile: String?
    var profileTileOverrides: [String: Bool]?
    var profileVersion: Int?
    var profileChosenAt: Date?

    /// Perfil efectivo: cualquier valor desconocido cae en Esencial.
    var effectiveProfile: String {
        let p = profile ?? "esencial"
        return ["esencial", "medio", "avanzado"].contains(p) ? p : "esencial"
    }

    /// Visibilidad efectiva de una ficha: override de la familia > columna legacy > perfil.
    func tileVisible(_ key: String) -> Bool {
        if let overrides = profileTileOverrides, let v = overrides[key] { return v }
        switch key {
        case "radio": return showRadioTile
        case "bank": return showBankTile
        case "whatsapp": return showWhatsappTile
        default: break
        }
        switch effectiveProfile {
        case "medio":
            return ["phone", "photos", "camera", "radio", "whatsapp", "messages"].contains(key)
        case "avanzado":
            return ["phone", "photos", "camera", "radio", "whatsapp", "messages",
                    "bank", "maps", "more_apps"].contains(key)
        default: // esencial
            return ["phone", "photos", "radio"].contains(key)
        }
    }

    var allowElderAlarmsValue: Bool {
        get { allowElderAlarms ?? true }
        set { allowElderAlarms = newValue }
    }
    var maxElderAlarmsValue: Int {
        get { maxElderAlarms ?? 2 }
        set { maxElderAlarms = newValue }
    }
    var medEscalationEnabledValue: Bool {
        get { medEscalationEnabled ?? false }
        set { medEscalationEnabled = newValue }
    }

    // Live telemetry written by the phone (elder_telemetry)
    var batteryPercent: Int
    var isCharging: Bool
    var inQuietMode: Bool
    var morningCheckinDate: String
    var locationName: String
    var latitude: Double
    var longitude: Double
    var telemetryUpdatedAt: Date?
    /// True once the phone has sent a real position (optional so older saved data still decodes).
    var hasLiveLocation: Bool?
    /// A2 (migración 021): modo de posición declarado por el móvil del mayor
    /// ("casa_uwb"/"exterior_gps"); nil = app anterior a la 021, se trata como casa.
    var positionMode: String? = nil
    /// True until real telemetry from the phone has been received.
    var telemetryIsSample: Bool

    var morningCheckinDone: Bool { morningCheckinDate == FamilyStore.todayString() }
    /// A2 (migración 021): true si el móvil declara modo exterior con telemetría
    /// FRESCA (publica cada ~1 min en exterior; 10 min de margen) y posición
    /// publicada. Un dato viejo, un "sin_posicion" o una fecha FUTURA (reloj
    /// desviado más allá de 2 min de desfase) no son evidencia de exterior
    /// (auditoría 10 dic 2026).
    var exteriorFresco: Bool {
        guard positionMode == "exterior_gps", hasLiveLocation == true,
              let t = telemetryUpdatedAt else { return false }
        let delta = Date().timeIntervalSince(t)
        return delta <= 10 * 60 && delta >= -120
    }
    var doctorWindowOpen: Bool { (doctorWindowUntil ?? .distantPast) > Date() }
    var tint: Color { Brand.tint(for: id) }
}

struct ElderContact: Identifiable, Codable, Equatable {
    var id: String = UUID().uuidString.lowercased()
    var elderId: String
    var name: String
    var relation: String
    var phone: String
    var isSpeedDial: Bool
    var autoAnswer: Bool
    var sortOrder: Int = 0
    var hasPhoto: Bool = false
    /// Example rows that only exist on this iPhone; dropped when the cloud connects.
    var isSample: Bool = false
}

struct ElderReminder: Identifiable, Codable, Equatable {
    var id: String = UUID().uuidString.lowercased()
    var elderId: String
    var timeHm: String
    var title: String
    var isFastingAlert: Bool
    var hasVoiceNote: Bool
    var hasBoxPhoto: Bool
    var confirmedDate: String = ""
    /// "medication" | "alarm" (migración 018); nil in data saved before it means a medicine.
    var kind: String?
    /// "family" | "elder": who set it. nil means the family.
    var createdBy: String?
    /// When she pressed «¡YA ME HE LEVANTADO!» (alarms only).
    var confirmedAt: Date?
    /// Ventana de escalado a la familia en minutos: 30/60/120
    /// (migración 027). Opcional para que los datos guardados por una
    /// versión anterior sigan decodificando.
    var medWindowMin: Int? = nil
    var isSample: Bool = false

    var medWindowMinValue: Int {
        get { MedConfirmPolicy.normalizeWindow(medWindowMin ?? MedConfirmPolicy.defaultWindowMin) }
        set { medWindowMin = MedConfirmPolicy.normalizeWindow(newValue) }
    }

    /// Una fila nueva para la misma medicina a otra hora (varias veces
    /// al día, «Copiar a otra hora»): id nuevo, aún sin confirmar, sin
    /// foto de caja ni voz propias hasta que se le pongan. Cada hora
    /// confirma y escala por separado (MedConfirmPolicy).
    func newRow(at otherTimeHm: String) -> ElderReminder {
        var r = self
        r.id = UUID().uuidString.lowercased()
        r.timeHm = otherTimeHm
        r.hasVoiceNote = false
        r.hasBoxPhoto = false
        r.confirmedDate = ""
        r.confirmedAt = nil
        r.isSample = false
        return r
    }

    enum Status { case taken, late, upcoming }

    var isAlarm: Bool { kind == "alarm" }
    var isSetByElder: Bool { createdBy == "elder" }

    /// nil if she has not stopped this alarm today; "" if she did at an unknown time; else "8:31".
    var stoppedTodayAt: String? {
        guard confirmedDate == FamilyStore.todayString() else { return nil }
        guard let confirmedAt, Calendar.current.isDateInToday(confirmedAt) else { return "" }
        let f = DateFormatter()
        f.locale = Locale(identifier: "es_ES")
        f.dateFormat = "H:mm"
        return f.string(from: confirmedAt)
    }

    var status: Status {
        if confirmedDate == FamilyStore.todayString() { return .taken }
        let now = Fmt.hourMinute(Date())
        return timeHm < now ? .late : .upcoming
    }
}

struct QuietGeofence: Identifiable, Codable, Equatable {
    var id: String = UUID().uuidString.lowercased()
    var elderId: String
    var name: String
    var kind: String // "church" | "clinic"
    var latitude: Double
    var longitude: Double
    var radiusMeters: Double
    var isSample: Bool = false

    var symbol: String { kind == "clinic" ? "cross.case.fill" : "building.columns.fill" }
    var kindLabel: String { kind == "clinic" ? "Médico" : "Iglesia" }
}

/// Aviso del AlertEngine del móvil del mayor (elder_alert_messages, migración 006).
/// El texto ya trae la marca [Lazarillo SIMULADO] mientras el canal real no esté autorizado.
/// La migración 015 añade id, acuse y resolución; un servidor antiguo los deja vacíos.
struct AlertMessage: Identifiable, Equatable {
    let elderId: String
    let alertaId: String
    let level: String
    let action: String
    let text: String
    let occurredAt: String
    let messageId: Int64
    let acknowledgedAt: String
    let acknowledgedBy: String
    let resolvedAt: String
    let resolvedBy: String

    init(elderId: String, alertaId: String, level: String, action: String, text: String,
         occurredAt: String, messageId: Int64 = 0, acknowledgedAt: String = "",
         acknowledgedBy: String = "", resolvedAt: String = "", resolvedBy: String = "") {
        self.elderId = elderId
        self.alertaId = alertaId
        self.level = level
        self.action = action
        self.text = text
        self.occurredAt = occurredAt
        self.messageId = messageId
        self.acknowledgedAt = acknowledgedAt
        self.acknowledgedBy = acknowledgedBy
        self.resolvedAt = resolvedAt
        self.resolvedBy = resolvedBy
    }

    var id: String {
        messageId > 0 ? "\(messageId)" : "\(elderId)|\(alertaId)|\(occurredAt)|\(text)"
    }

    var acknowledged: Bool { !acknowledgedAt.isEmpty }
    var resolved: Bool { !resolvedAt.isEmpty }
    /// Se puede pulsar «Me encargo»: hay id de mensaje y nadie lo ha cogido aún.
    var pendingAck: Bool { messageId > 0 && !acknowledged && !resolved }

    /// 0 INFO … 3 CRITICO (mismo orden que AlertsCore en Android).
    var levelRank: Int {
        switch level {
        case "CRITICO": return 3
        case "AVISO": return 2
        case "VIGILANCIA": return 1
        default: return 0
        }
    }

    /// occurred_at en la hora local, p. ej. "9 dic 13:30"; "" si no se entiende.
    var dateLabel: String { Self.shortLabel(occurredAt) }

    /// «Atendido por ti», «Atendido por un familiar» o «Resuelto», con fecha local.
    func statusLabel(currentUserId: String?) -> String {
        if resolved {
            return Self.withDate("Resuelto", resolvedAt)
        }
        if acknowledged {
            let mine = currentUserId != nil && currentUserId == acknowledgedBy
            return Self.withDate(mine ? "Atendido por ti" : "Atendido por un familiar",
                                 acknowledgedAt)
        }
        return ""
    }

    private static func withDate(_ label: String, _ iso: String) -> String {
        let date = shortLabel(iso)
        return date.isEmpty ? label : "\(label) · \(date)"
    }

    private static func shortLabel(_ iso: String) -> String {
        guard let date = parseDate(iso) else { return "" }
        let f = DateFormatter()
        f.locale = Fmt.es
        f.dateFormat = "d MMM HH:mm"
        return f.string(from: date).replacingOccurrences(of: ".", with: "")
    }

    /// Filas de PostgREST (ya ordenadas por occurred_at desc). Las que no traen texto se saltan.
    static func parse(_ rows: [[String: Any]]) -> [AlertMessage] {
        rows.compactMap { row in
            let text = row["texto"] as? String ?? ""
            guard !text.isEmpty else { return nil }
            return AlertMessage(
                elderId: row["elder_id"] as? String ?? "",
                alertaId: row["alerta_id"] as? String ?? "",
                level: row["nivel"] as? String ?? "INFO",
                action: row["accion"] as? String ?? "",
                text: text,
                occurredAt: row["occurred_at"] as? String ?? "",
                messageId: (row["id"] as? NSNumber)?.int64Value ?? 0,
                acknowledgedAt: row["acknowledged_at"] as? String ?? "",
                acknowledgedBy: row["acknowledged_by"] as? String ?? "",
                resolvedAt: row["resolved_at"] as? String ?? "",
                resolvedBy: row["resolved_by"] as? String ?? "")
        }
    }

    private static func parseDate(_ s: String) -> Date? {
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = fractional.date(from: s) { return d }
        let plain = ISO8601DateFormatter()
        plain.formatOptions = [.withInternetDateTime]
        return plain.date(from: s)
    }
}

/// Confirmación con significado de un aviso (migración 022): «voy» y
/// «llamo» detienen el escalado, «no_puedo» lo acelera. Espejo de
/// AlertsCore.confirmBody + FamilyStore.confirmAlert (Android).
enum AlertConfirm {
    static let kinds = ["voy", "llamo", "no_puedo"]

    static func isValid(_ kind: String) -> Bool { kinds.contains(kind) }

    /// Cuerpo de rpc/lazarillo_confirm_alert: p_message_id y p_kind.
    static func args(messageId: Int64, kind: String) -> [String: Any] {
        ["p_message_id": messageId, "p_kind": kind]
    }

    static func toast(kind: String) -> String {
        switch kind {
        case "voy": return "Confirmado: vas tú."
        case "llamo": return "Confirmado: llamas tú."
        default: return "Confirmado: no puedes. Se avisa al siguiente."
        }
    }
}

struct Toast: Identifiable, Equatable {
    enum Kind { case success, info, warning }
    let id = UUID()
    let text: String
    let kind: Kind
}

enum CloudState: Equatable {
    case notConfigured
    case untested
    case ok(Date)
    case failed(String)
}

enum SyncOutcome: Equatable {
    case local
    case sent
    case failed(String)
}

/// Resultado de «Borrar mis datos»: datos/membresía y, si está desplegada, la cuenta Auth.
enum DataDeletionOutcome: Equatable {
    case deleted(accountDeleted: Bool, accountUnavailable: Bool)
    case partiallyDeleted(authError: String)
    case failed(String)

    var dataDeleted: Bool {
        switch self {
        case .deleted, .partiallyDeleted: return true
        case .failed: return false
        }
    }

    var message: String {
        switch self {
        case .deleted(let accountDeleted, let accountUnavailable):
            if accountDeleted { return "Tus datos y tu cuenta se han borrado." }
            if accountUnavailable {
                return "Tus datos se han borrado. La cuenta de acceso (email) sigue existiendo: "
                    + "para borrarla, escribe a soporte."
            }
            return "Tus datos se han borrado, pero la cuenta de acceso no se pudo borrar."
        case .partiallyDeleted(let why):
            return "Tus datos se han borrado, pero la cuenta no se pudo borrar: \(why)"
        case .failed(let why):
            return "No se borró nada: \(why)"
        }
    }
}

/// A pending delete that has not reached the cloud yet, so refresh() must not bring it back.
struct PendingDelete: Codable, Equatable, Hashable {
    var table: String
    var id: String
}

private struct Snapshot: Codable {
    var version: Int
    var selectedElderId: String
    var elders: [ElderProfile]
    var contacts: [ElderContact]
    var reminders: [ElderReminder]
    var geofences: [QuietGeofence]
    var pendingDeletes: [PendingDelete]
    /// Columnas de `elders` editadas aquí y aún no aceptadas por la
    /// nube, como JSON (elderId -> columna -> valor). Opcional para
    /// que una foto guardada por una versión anterior siga
    /// decodificando; sin esto, un cambio sin enviar se perdía al
    /// cerrar la app (paridad con Android).
    var pendingElderFieldsJson: String?
}

// MARK: - Store

@MainActor
final class FamilyStore: ObservableObject {
    static let snapshotVersion = 3
    /// The phone pulls from the cloud every 3 minutes (LazarilloCoreService.SYNC_INTERVAL_MS).
    static let phoneSyncMinutes = 3

    @Published var elders: [ElderProfile] { didSet { scheduleSave() } }
    @Published var contacts: [ElderContact] { didSet { scheduleSave() } }
    @Published var reminders: [ElderReminder] { didSet { scheduleSave() } }
    @Published var geofences: [QuietGeofence] { didSet { scheduleSave() } }
    @Published private(set) var expiredNotices: [ExpiredNotice] = []
    @Published private(set) var expiredNoticesStatus = ""
    private var noticeCloudGeneration = 0
    /// Agenda (023, docs/AGENDA.md): citas, acks y refusals tal como se
    /// leyeron de la nube; sin nube/ejemplo no se inventa ninguna cita.
    @Published private(set) var agendaEvents: [AgendaCore.Event] = []
    @Published private(set) var agendaAcks: [AgendaCore.Ack] = []
    @Published private(set) var agendaRefusals: [AgendaCore.Refusal] = []
    /// "" sin leer, "loaded", "unavailable" (sin migración 023) o "error".
    @Published private(set) var agendaStatus = ""
    /// Cola offline de agenda (§4): cambios guardados en este iPhone
    /// que la nube aún no ha aceptado, y avisos de conflicto/rechazo
    /// hasta que se leen. Se persisten aparte, atados a la identidad
    /// de la nube (url + cuenta), como en Android.
    @Published private(set) var agendaQueue: [AgendaQueue.Op] = []
    @Published private(set) var agendaNotices: [AgendaQueue.Notice] = []
    private var agendaInFlight: Set<String> = []
    private var agendaFlushing = false
    /// Volumen mínimo (026, docs/VOLUMEN_REMOTO.md), tras
    /// RemoteVolumeCard.enabled=false: con el flag apagado ni se lee.
    @Published private(set) var volumeLevels:
        [String: RemoteVolumeCard.Levels] = [:]
    @Published private(set) var volumeNoticeTexts: [String: [String]] = [:]
    /// "" sin leer, "loaded", "unavailable" (sin 026) o "error".
    @Published private(set) var volumeStatus = ""
    private var cloudIdentityGeneration = 0
    /// Avisos con un acuse/confirmación en vuelo (no lanzar la RPC 2 veces).
    private var alertsBeingAcknowledged: Set<Int64> = []

    private func clearExpiredNotices() {
        noticeCloudGeneration += 1
        expiredNotices = []
        expiredNoticesStatus = ""
        agendaEvents = []
        agendaAcks = []
        agendaRefusals = []
        agendaStatus = ""
        volumeLevels = [:]
        volumeNoticeTexts = [:]
        volumeStatus = ""
        cloudIdentityGeneration += 1
    }

    @Published var alerts: [AlertMessage] = []
    @Published var selectedElderId: String { didSet { scheduleSave() } }
    private var pendingDeletes: Set<PendingDelete> { didSet { scheduleSave() } }

    @Published var toast: Toast?
    @Published private(set) var cloud: CloudState
    @Published private(set) var supabaseUrl: String
    @Published private(set) var supabaseKey: String
    /// Supabase Auth login (enlace multifamilia, migración 004/008): desde la 004 la anon key
    /// sola no lee ni escribe nada; cada llamada lleva el token de sesión de la cuenta.
    @Published private(set) var authEmail: String
    @Published private(set) var authPassword: String
    @Published private(set) var isRefreshing = false
    @Published private(set) var lastElderSync: SyncOutcome?
    /// Columnas que la nube tiene de verdad en `elders` (se aprende en cada refresco).
    @Published private(set) var cloudElderColumns: Set<String>?

    private var saveTask: Task<Void, Never>?
    private var toastTask: Task<Void, Never>?
    private var elderPushTasks: [String: Task<Void, Never>] = [:]
    /// Columns edited here and not yet sent, per grandparent. refresh() leaves them alone.
    /// Persistidas en la foto local: sobreviven al cierre de la app.
    private var pendingElderFields: [String: [String: Any]] = [:]
    /// Columns being sent right now, per grandparent. refresh() leaves
    /// them alone too, and the snapshot keeps them as unsent.
    private var inFlightElderFields: [String: [String: Any]] = [:]
    private var imageCache: [String: UIImage] = [:]

    init() {
        let url = UserDefaults.standard.string(forKey: "supabase_url") ?? ""
        let key = UserDefaults.standard.string(forKey: "supabase_key") ?? ""
        supabaseUrl = url
        supabaseKey = key
        authEmail = UserDefaults.standard.string(forKey: "auth_email") ?? ""
        authPassword = Keychain.read("auth_password", migratingFrom: .standard) ?? ""
        cloud = (url.isEmpty || key.isEmpty) ? .notConfigured : .untested

        let snapshot = Self.loadSnapshot()
        if let snap = snapshot {
            elders = snap.elders
            contacts = snap.contacts
            reminders = snap.reminders
            geofences = snap.geofences
            selectedElderId = snap.selectedElderId
            pendingDeletes = Set(snap.pendingDeletes)
        } else {
            elders = Seed.elders
            contacts = Seed.contacts
            reminders = Seed.reminders
            geofences = Seed.geofences
            selectedElderId = "manolo"
            pendingDeletes = []
        }
        // Una nube sin mayores deja la lista vacía: la selección no puede apuntar a nadie.
        if !elders.contains(where: { $0.id == selectedElderId }) {
            selectedElderId = elders.first?.id ?? ""
        }
        // Sample telemetry should look like "today", not like the day it was seeded.
        let today = Self.todayString()
        for i in elders.indices where elders[i].telemetryIsSample {
            elders[i].morningCheckinDate = today
        }
        // Cambios de ajustes sin enviar de la sesión anterior: se
        // reintentan en el próximo refresco, como en Android. Solo de
        // mayores que siguen en la foto local.
        if let snap = snapshot,
           let restored = Self.decodePendingElderFields(
               snap.pendingElderFieldsJson) {
            let known = Set(elders.map(\.id))
            pendingElderFields = restored.filter {
                known.contains($0.key) && !$0.value.isEmpty
            }
        }
        loadAgendaQueue()
    }

    var isCloudConfigured: Bool { !supabaseUrl.isEmpty && !supabaseKey.isEmpty }

    /// The cloud answered at least once.
    var hasLiveData: Bool {
        if case .ok = cloud { return true }
        return false
    }

    /// Battery, GPS and check-in of this grandparent come from their phone, not from the example.
    func isLive(_ elder: ElderProfile) -> Bool {
        hasLiveData && !elder.telemetryIsSample
    }

    // MARK: Selection

    var currentElderIndex: Int {
        elders.firstIndex(where: { $0.id == selectedElderId }) ?? 0
    }

    /// Nunca revienta: sin mayores devuelve una ficha vacía y la UI enseña su estado vacío.
    var currentElder: ElderProfile {
        elders.first(where: { $0.id == selectedElderId }) ?? elders.first ?? Self.noElder
    }

    private static let noElder = ElderProfile(
        id: "", name: "", age: 0, phone: "", deviceName: "", secretFamilyWord: "",
        showRadioTile: false, showBankTile: false, showWhatsappTile: false,
        autoSpeakerphone: false, blockUnknownCallers: false, doctorWindowUntil: nil,
        batteryPercent: 0, isCharging: false, inQuietMode: false, morningCheckinDate: "",
        locationName: "", latitude: 0, longitude: 0, telemetryUpdatedAt: nil,
        telemetryIsSample: true)

    func contacts(for elderId: String) -> [ElderContact] {
        contacts.filter { $0.elderId == elderId }
            .sorted { ($0.sortOrder, $0.id) < ($1.sortOrder, $1.id) }
    }

    /// LazarilloOS shows the first three contacts of the list on its home screen
    /// (HomeActivity), in sort order. `is_speed_dial` is not used by the phone.
    func speedDial(for elderId: String) -> [ElderContact] {
        Array(contacts(for: elderId).prefix(3))
    }

    func reminders(for elderId: String) -> [ElderReminder] {
        reminders.filter { $0.elderId == elderId }.sorted { $0.timeHm < $1.timeHm }
    }

    /// Medicine reminders only (no wake-up alarms).
    func medications(for elderId: String) -> [ElderReminder] {
        reminders(for: elderId).filter { !$0.isAlarm }
    }

    /// Wake-up alarms only.
    func alarms(for elderId: String) -> [ElderReminder] {
        reminders(for: elderId).filter(\.isAlarm)
    }

    func geofences(for elderId: String) -> [QuietGeofence] {
        geofences.filter { $0.elderId == elderId }
    }

    // MARK: Elder settings (debounced, only the changed columns)

    /// False solo cuando se sabe que la nube no tiene esta columna de `elders`
    /// (migración sin aplicar): el ajuste no se ofrece, porque enviarlo haría que
    /// la nube rechazara también el resto de ajustes que van con él.
    func cloudHasElderColumn(_ column: String) -> Bool {
        guard isCloudConfigured, let columns = cloudElderColumns else { return true }
        return columns.contains(column)
    }

    /// A binding to one setting of the selected grandparent. Writes go straight into
    /// `elders` and only `column` is sent to the cloud, after a short pause.
    /// `column == nil` means the setting lives only on this iPhone.
    func binding<T>(_ keyPath: WritableKeyPath<ElderProfile, T>, column: String?) -> Binding<T> {
        Binding(
            get: { self.currentElder[keyPath: keyPath] },
            set: { newValue in
                let i = self.currentElderIndex
                self.elders[i][keyPath: keyPath] = newValue
                guard let column else { return }
                self.queueElderField(self.elders[i].id, column: column, value: newValue)
            }
        )
    }

    /// Interruptor del escalado de medicinas (027) para el mayor de la
    /// pantalla que lo pide, nunca «el seleccionado ahora»: una
    /// pantalla vieja no puede escribir en otro mayor. Solo la columna
    /// del flag viaja a la nube, con la pausa de siempre.
    func setMedEscalationEnabled(_ on: Bool, elderId: String) {
        guard let i = elders.firstIndex(where: { $0.id == elderId }) else { return }
        elders[i].medEscalationEnabledValue = on
        queueElderField(elderId, column: "med_escalation_enabled", value: on)
    }

    private func queueElderField(_ elderId: String, column: String, value: Any) {
        pendingElderFields[elderId, default: [:]][column] = value
        elderPushTasks[elderId]?.cancel()
        lastElderSync = nil
        // Persistido ya: si la app se cierra antes de enviar, el
        // cambio sigue pendiente al volver (paridad con Android).
        scheduleSave()
        elderPushTasks[elderId] = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 900_000_000)
            guard !Task.isCancelled, let self else { return }
            await self.pushElderFields(elderId)
        }
    }

    /// Envía las columnas pendientes de un mayor. Mientras viajan
    /// cuentan como no enviadas (refresh no las pisa y la foto local
    /// las guarda); si la nube las rechaza vuelven a pendientes sin
    /// pisar ediciones más nuevas hechas entretanto.
    private func pushElderFields(_ elderId: String) async {
        elderPushTasks[elderId] = nil
        // Sin nube no se da por enviado: queda pendiente (persistido)
        // para cuando se conecte; refresh lo descarta si el mayor ya
        // no está en esa nube.
        guard isCloudConfigured else { return }
        // Taken out before sending so edits made meanwhile are kept
        // for the next push.
        guard let fields = pendingElderFields[elderId],
              !fields.isEmpty else { return }
        pendingElderFields[elderId] = nil
        for (k, v) in fields {
            inFlightElderFields[elderId, default: [:]][k] = v
        }
        scheduleSave()
        let outcome = await send("PATCH", "elders?id=eq.\(elderId)",
                                 body: fields, mustMatch: true)
        for k in fields.keys {
            inFlightElderFields[elderId]?[k] = nil
        }
        if inFlightElderFields[elderId]?.isEmpty == true {
            inFlightElderFields[elderId] = nil
        }
        if case .failed = outcome {
            for (k, v) in fields
            where pendingElderFields[elderId]?[k] == nil {
                pendingElderFields[elderId, default: [:]][k] = v
            }
        }
        lastElderSync = outcome
        // Guardado para que un cambio fallido se reintente también
        // tras reiniciar la app.
        scheduleSave()
    }

    /// Columnas que refresh() no debe pisar: pendientes + en vuelo.
    private func blockedElderFields(_ elderId: String) -> [String: Any] {
        var blocked = inFlightElderFields[elderId] ?? [:]
        for (k, v) in pendingElderFields[elderId] ?? [:] {
            blocked[k] = v
        }
        return blocked
    }

    /// Esperando + enviándose ahora, por mayor (esperando gana: es
    /// más nuevo). Es lo que guarda la foto local.
    private func unsentElderFields() -> [String: [String: Any]] {
        var all: [String: [String: Any]] = [:]
        for source in [inFlightElderFields, pendingElderFields] {
            for (elderId, fields) in source {
                for (k, v) in fields {
                    all[elderId, default: [:]][k] = v
                }
            }
        }
        return all
    }

    private static func encodePendingElderFields(
        _ fields: [String: [String: Any]]) -> String? {
        let clean = fields.filter { !$0.value.isEmpty }
        guard !clean.isEmpty,
              JSONSerialization.isValidJSONObject(clean),
              let data = try? JSONSerialization.data(
                withJSONObject: clean, options: [.sortedKeys])
        else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private static func decodePendingElderFields(
        _ json: String?) -> [String: [String: Any]]? {
        guard let json, let data = json.data(using: .utf8),
              let parsed = (try? JSONSerialization.jsonObject(
                with: data)) as? [String: [String: Any]]
        else { return nil }
        return parsed
    }

    // MARK: Perfil de simplificación (diseño v2.5, migración 007)

    /// Elección del perfil en el alta (una sola vez; firstChoice=true registra el
    /// consentimiento del titular) y cambio posterior desde esta app. El mayor no
    /// puede cambiarlo desde su móvil. profile_version la sube el trigger de la
    /// migración 007; el móvil aplica el cambio en su próxima sincronización.
    func chooseProfile(_ profile: String, firstChoice: Bool) {
        guard ["esencial", "medio", "avanzado"].contains(profile) else { return }
        let i = currentElderIndex
        let id = elders[i].id
        elders[i].profile = profile
        elders[i].profileChosenAt = Date()
        let nowIso = Self.iso.string(from: Date())
        queueElderField(id, column: "profile", value: profile)
        queueElderField(id, column: "profile_chosen_at", value: nowIso)
        if firstChoice {
            queueElderField(id, column: "consent_at", value: nowIso)
            queueElderField(id, column: "consent_text_version", value: "v2.5-2026-12-08")
        }
    }

    /// Personalizar una ficha sobre el perfil: override + reflejo en la columna
    /// legacy show_*_tile, para que un móvil aún sin perfiles vea lo mismo.
    func setProfileTileOverride(_ key: String, _ on: Bool) {
        let i = currentElderIndex
        let id = elders[i].id
        var tiles = elders[i].profileTileOverrides ?? [:]
        tiles[key] = on
        elders[i].profileTileOverrides = tiles
        queueElderField(id, column: "profile_overrides", value: ["tiles": tiles])
        switch key {
        case "radio":
            elders[i].showRadioTile = on
            queueElderField(id, column: "show_radio_tile", value: on)
        case "bank":
            elders[i].showBankTile = on
            queueElderField(id, column: "show_bank_tile", value: on)
        case "whatsapp":
            elders[i].showWhatsappTile = on
            queueElderField(id, column: "show_whatsapp_tile", value: on)
        default:
            break
        }
    }

    /// Asistente del alta (diseño v2.5 §3): sugiere un perfil; la edad solo orienta.
    static func suggestProfile(vision: Int, tech: Int, lists: Int, age: Int) -> String {
        if tech == 2 && lists == 2 { return "esencial" }
        let score = (2 - vision) + (2 - tech) + (2 - lists)
        let out = score >= 5 ? "avanzado" : (score >= 3 ? "medio" : "esencial")
        if age >= 85 && out == "avanzado" { return "medio" }
        return out
    }

    func openDoctorWindow(hours: Int = 3) {
        let i = currentElderIndex
        let until = Date().addingTimeInterval(TimeInterval(hours * 3600))
        elders[i].doctorWindowUntil = until
        let (id, name) = (elders[i].id, elders[i].name)
        Task {
            let outcome = await send("PATCH", "elders?id=eq.\(id)",
                                     body: ["doctor_window_until": Self.iso.string(from: until)], mustMatch: true)
            report(outcome, what: "Ventana para el médico abierta hasta las \(Fmt.hourMinute(until))", elder: name)
        }
    }

    func closeDoctorWindow() {
        let i = currentElderIndex
        elders[i].doctorWindowUntil = nil
        let (id, name) = (elders[i].id, elders[i].name)
        Task {
            let outcome = await send("PATCH", "elders?id=eq.\(id)",
                                     body: ["doctor_window_until": NSNull()], mustMatch: true)
            report(outcome, what: "Ventana para el médico cerrada", elder: name)
        }
    }

    // MARK: Contacts

    func saveContact(_ contact: ElderContact, photo: UIImage?) {
        var c = contact
        c.isSample = false
        if let photo {
            storeImage(photo, key: "contact-\(c.id)")
            c.hasPhoto = true
        }
        if let i = contacts.firstIndex(where: { $0.id == c.id }) {
            contacts[i] = c
        } else {
            c.sortOrder = (contacts(for: c.elderId).map(\.sortOrder).max() ?? -1) + 1
            contacts.append(c)
        }
        let elderName = name(of: c.elderId)
        Task {
            let outcome = await upsert("elder_contacts", Self.payload(c))
            report(outcome, what: "Contacto «\(c.name)» guardado", elder: elderName)
        }
    }

    func deleteContacts(_ ids: [String]) {
        let removed = contacts.filter { ids.contains($0.id) }
        guard let elderId = removed.first?.elderId else { return }
        contacts.removeAll { ids.contains($0.id) }
        for c in removed { removeImage(key: "contact-\(c.id)") }
        let lastOne = contacts(for: elderId).isEmpty
        deleteRemote("elder_contacts", rows: removed.filter { !$0.isSample }.map(\.id),
                     what: removed.count == 1 ? "Contacto «\(removed[0].name)» quitado" : "Contactos quitados",
                     elder: name(of: elderId),
                     lastOneWarning: lastOne ? "Su móvil conservará sus contactos hasta que añadas otro." : nil)
    }

    func moveContacts(elderId: String, from: IndexSet, to: Int) {
        var list = contacts(for: elderId)
        list.move(fromOffsets: from, toOffset: to)
        var changed: [ElderContact] = []
        for (order, item) in list.enumerated() {
            if let i = contacts.firstIndex(where: { $0.id == item.id }), contacts[i].sortOrder != order {
                contacts[i].sortOrder = order
                changed.append(contacts[i])
            }
        }
        let real = changed.filter { !$0.isSample }
        guard !real.isEmpty else { return }
        let elderName = name(of: elderId)
        Task {
            var worst: SyncOutcome = .sent
            for c in real {
                let o = await upsert("elder_contacts", Self.payload(c))
                if case .failed = o { worst = o } else if o == .local { worst = .local }
            }
            if case .failed = worst { report(worst, what: "Nuevo orden guardado", elder: elderName) }
        }
    }

    private static func payload(_ c: ElderContact) -> [String: Any] {
        ["id": c.id, "elder_id": c.elderId, "name": c.name, "relation": c.relation,
         "phone": c.phone, "is_speed_dial": c.isSpeedDial, "auto_answer": c.autoAnswer,
         "sort_order": c.sortOrder]
    }

    // MARK: Reminders

    /// Adds a new reminder or replaces an existing one with the same id.
    func saveReminder(_ reminder: ElderReminder, boxPhoto: UIImage?, voiceFile: URL?) {
        let r = putReminder(reminder, boxPhoto: boxPhoto, voiceFile: voiceFile)
        let elderName = name(of: r.elderId)
        Task {
            let outcome = await upsert("elder_reminders", Self.payload(r))
            report(outcome, what: "\(r.isAlarm ? "Despertador" : "Aviso") de las \(r.timeHm) guardado", elder: elderName)
        }
    }

    /// Añade varias filas de una medicina de una vez (varias horas al
    /// día, «Copiar a otra hora»): cada fila es su propia fila
    /// `elder_reminders` con el mismo título, y la familia oye un solo
    /// resultado honesto para todo el lote, no un aviso por hora. La
    /// foto de la caja y la voz (si las hay) se quedan en este iPhone,
    /// copiadas a cada fila.
    func addReminders(_ rows: [ElderReminder], boxPhoto: UIImage?, voiceFile: URL?) {
        guard !rows.isEmpty else { return }
        var saved: [ElderReminder] = []
        for row in rows {
            saved.append(putReminder(row, boxPhoto: boxPhoto, voiceFile: voiceFile))
        }
        let first = saved[0]
        let what = MedTimes.savedWhat(title: first.title, times: saved.map(\.timeHm))
        let elderName = name(of: first.elderId)
        Task {
            var worst: SyncOutcome = .sent
            var failedTimes: [String] = []
            for r in saved {
                let outcome = await upsert("elder_reminders", Self.payload(r))
                if case .failed = outcome {
                    worst = outcome
                    failedTimes.append(r.timeHm)
                } else if outcome == .local, worst == .sent {
                    worst = .local
                }
            }
            if case .failed = worst, failedTimes.count < saved.count {
                showToast("\(what) en este iPhone, pero "
                          + MedTimes.failedPart(failedTimes: failedTimes,
                                                total: saved.count)
                          + ". Se reintentará.", kind: .warning)
            } else {
                report(worst, what: what, elder: elderName)
            }
        }
    }

    /// Añade el aviso aquí o reemplaza el de su id; se queda la foto de
    /// la caja y la voz (si las hay) en este iPhone.
    private func putReminder(_ reminder: ElderReminder, boxPhoto: UIImage?,
                             voiceFile: URL?) -> ElderReminder {
        var r = reminder
        r.isSample = false
        if let boxPhoto {
            storeImage(boxPhoto, key: "box-\(r.id)")
            r.hasBoxPhoto = true
        }
        if let voiceFile {
            let dest = Self.fileURL("voice-\(r.id).m4a")
            try? FileManager.default.removeItem(at: dest)
            if (try? FileManager.default.copyItem(at: voiceFile, to: dest)) != nil {
                r.hasVoiceNote = true
            }
        }
        if let i = reminders.firstIndex(where: { $0.id == r.id }) {
            reminders[i] = r
        } else {
            reminders.append(r)
        }
        return r
    }

    /// `kind` and `created_by` go only for alarms, so medicines still save on a cloud
    /// sin la migración 018.
    private static func payload(_ r: ElderReminder) -> [String: Any] {
        var body: [String: Any] = ["id": r.id, "elder_id": r.elderId, "time_hm": r.timeHm,
                                   "title": r.title, "is_fasting_alert": r.isFastingAlert, "active": true]
        if r.isAlarm {
            body["kind"] = "alarm"
            body["created_by"] = r.createdBy ?? "family"
        }
        // Ventana 30/60/120 (027): viaja siempre en medicinas, también
        // al volver a 60 (omitirla en un upsert no resetearía la nube).
        // Exige la 027 aplicada, como el select de elders con el flag.
        if !r.isAlarm && !r.isFastingAlert {
            body["med_window_min"] = r.medWindowMinValue
        }
        return body
    }

    func deleteReminders(_ ids: [String]) {
        let removed = reminders.filter { ids.contains($0.id) }
        guard let elderId = removed.first?.elderId else { return }
        reminders.removeAll { ids.contains($0.id) }
        for r in removed {
            removeImage(key: "box-\(r.id)")
            try? FileManager.default.removeItem(at: Self.fileURL("voice-\(r.id).m4a"))
        }
        let alarms = removed[0].isAlarm
        // The warning is about medicines; the last alarm going away needs none.
        let lastOne = !alarms && medications(for: elderId).isEmpty
        deleteRemote("elder_reminders", rows: removed.filter { !$0.isSample }.map(\.id),
                     what: removed.count == 1
                        ? "\(alarms ? "Despertador" : "Aviso") de las \(removed[0].timeHm) quitado"
                        : (alarms ? "Despertadores quitados" : "Avisos quitados"),
                     elder: name(of: elderId),
                     lastOneWarning: lastOne ? "Ojo: su móvil seguirá avisando hasta que añadas otra medicina." : nil)
    }

    func voiceURL(for reminder: ElderReminder) -> URL? {
        let url = Self.fileURL("voice-\(reminder.id).m4a")
        return FileManager.default.fileExists(atPath: url.path) ? url : nil
    }

    // MARK: Quiet places

    func addGeofence(_ zone: QuietGeofence) {
        geofences.append(zone)
        let elderName = name(of: zone.elderId)
        Task {
            let outcome = await upsert("elder_geofences", Self.payload(zone))
            report(outcome, what: "Lugar «\(zone.name)» guardado", elder: elderName)
        }
    }

    func deleteGeofence(_ zone: QuietGeofence) {
        geofences.removeAll { $0.id == zone.id }
        deleteRemote("elder_geofences", rows: zone.isSample ? [] : [zone.id],
                     what: "Lugar «\(zone.name)» quitado", elder: name(of: zone.elderId), lastOneWarning: nil)
    }

    private static func payload(_ z: QuietGeofence) -> [String: Any] {
        ["id": z.id, "elder_id": z.elderId, "name": z.name, "kind": z.kind,
         "latitude": z.latitude, "longitude": z.longitude, "radius_m": z.radiusMeters]
    }

    // MARK: Deletes that survive failures

    private func deleteRemote(_ table: String, rows: [String], what: String, elder: String, lastOneWarning: String?) {
        guard isCloudConfigured, !rows.isEmpty else {
            showToast("\(what).", kind: .success)
            return
        }
        for id in rows { pendingDeletes.insert(PendingDelete(table: table, id: id)) }
        Task {
            var outcome: SyncOutcome = .sent
            for id in rows {
                let o = await deleteRequest(PendingDelete(table: table, id: id))
                if case .failed = o { outcome = o }
            }
            if case .failed(let why) = outcome {
                showToast("\(what) en este iPhone, pero la nube no lo aceptó: \(why) Se reintentará.", kind: .warning)
            } else if let lastOneWarning {
                showToast("\(what). \(lastOneWarning)", kind: .info)
            } else {
                report(outcome, what: what, elder: elder)
            }
        }
    }

    /// Contacts and places are deleted; reminders are switched off (the phone only pulls active ones).
    private func deleteRequest(_ d: PendingDelete) async -> SyncOutcome {
        let outcome = d.table == "elder_reminders"
            ? await send("PATCH", "elder_reminders?id=eq.\(d.id)", body: ["active": false])
            : await send("DELETE", "\(d.table)?id=eq.\(d.id)", body: nil)
        if outcome == .sent { pendingDeletes.remove(d) }
        return outcome
    }

    private func retryPendingDeletes() async {
        for d in pendingDeletes { _ = await deleteRequest(d) }
    }

    private func isPendingDelete(_ table: String, _ id: String) -> Bool {
        pendingDeletes.contains(PendingDelete(table: table, id: id))
    }

    // MARK: Images

    func image(for key: String) -> UIImage? {
        if let cached = imageCache[key] { return cached }
        guard let data = try? Data(contentsOf: Self.fileURL("\(key).jpg")),
              let img = UIImage(data: data) else { return nil }
        imageCache[key] = img
        return img
    }

    func contactImage(_ c: ElderContact) -> UIImage? {
        c.hasPhoto ? image(for: "contact-\(c.id)") : nil
    }

    private func storeImage(_ image: UIImage, key: String) {
        let resized = image.resizedToFit(maxSide: 720)
        imageCache[key] = resized
        if let data = resized.jpegData(compressionQuality: 0.85) {
            try? data.write(to: Self.fileURL("\(key).jpg"), options: .atomic)
        }
    }

    private func removeImage(key: String) {
        imageCache[key] = nil
        try? FileManager.default.removeItem(at: Self.fileURL("\(key).jpg"))
    }

    private func name(of elderId: String) -> String {
        elders.first(where: { $0.id == elderId })?.name ?? ""
    }

    // MARK: Agenda (023, docs/AGENDA.md)

    /// Citas activas de este mayor, próximas primero.
    func agendaEventsFor(_ elderId: String) -> [AgendaCore.Event] {
        AgendaCore.sortedForFamily(agendaEvents.filter { $0.elderId == elderId },
                                   todayIso: Self.todayString())
    }

    func agendaAckFor(eventId: String, occurrenceDate: String) -> AgendaCore.Ack? {
        agendaAcks.first { $0.eventId == eventId && $0.occurrenceDate == occurrenceDate }
    }

    func agendaRefusalFor(_ eventId: String) -> AgendaCore.Refusal? {
        agendaRefusals.first { $0.eventId == eventId }
    }

    /// Lectura en el refresco, espejo de Android: sin la migración 023 la
    /// nube responde 404 y no rompe nada; si la lectura falla se conserva
    /// lo último leído y la pestaña lo dice (docs/AGENDA.md §4).
    private func refreshAgenda(ids: String, realIds: Set<String>) async {
        let (data, status, error) = await rawRequest(
            "GET",
            "elder_events?elder_id=in.(\(ids))&active=is.true"
                + "&select=id,elder_id,title,place,event_date,event_time,repeat,"
                + "remind_day_before,remind_same_day,lead_minutes,version_at,updated_at"
                + "&order=event_date.asc,id.asc&limit=1000",
            body: nil)
        if status == 404 {
            agendaStatus = "unavailable"
            return
        }
        guard error == nil, (200..<300).contains(status) else {
            agendaStatus = "error"
            return
        }
        agendaStatus = "loaded"
        agendaEvents = Self.rows(data).compactMap { row in
            guard let id = row["id"] as? String, !id.isEmpty,
                  let elderId = row["elder_id"] as? String, realIds.contains(elderId)
            else { return nil }
            var event = AgendaCore.Event()
            event.id = id
            event.elderId = elderId
            event.title = row["title"] as? String ?? ""
            event.place = row["place"] as? String ?? ""
            event.dateIso = row["event_date"] as? String ?? ""
            event.timeHm = AgendaCore.timeHmFromRow(row["event_time"] as? String)
            event.repeatKind = row["repeat"] as? String ?? "none"
            event.remindDayBefore = row["remind_day_before"] as? Bool ?? true
            event.remindSameDay = row["remind_same_day"] as? Bool ?? true
            event.leadMinutes = (row["lead_minutes"] as? NSNumber)?.intValue ?? 60
            event.versionAt = (row["version_at"] as? NSNumber)?.int64Value ?? 0
            event.updatedAt = row["updated_at"] as? String ?? ""
            return event
        }
        agendaAcks = []
        let (ackData, ackStatus, ackError) = await rawRequest(
            "GET",
            "elder_event_acks?elder_id=in.(\(ids))"
                + "&select=event_id,elder_id,occurrence_date,day_before_at,same_day_at,"
                + "spoken_at,seen_at,confirmed_at,confirm_method"
                + "&order=occurrence_date.desc&limit=1000",
            body: nil)
        if ackError == nil, (200..<300).contains(ackStatus) {
            agendaAcks = Self.rows(ackData).compactMap { row in
                guard let eventId = row["event_id"] as? String, !eventId.isEmpty
                else { return nil }
                var ack = AgendaCore.Ack()
                ack.eventId = eventId
                ack.elderId = row["elder_id"] as? String ?? ""
                ack.occurrenceDate = row["occurrence_date"] as? String ?? ""
                ack.dayBeforeAt = row["day_before_at"] as? String ?? ""
                ack.sameDayAt = row["same_day_at"] as? String ?? ""
                ack.spokenAt = row["spoken_at"] as? String ?? ""
                ack.seenAt = row["seen_at"] as? String ?? ""
                ack.confirmedAt = row["confirmed_at"] as? String ?? ""
                ack.confirmMethod = row["confirm_method"] as? String ?? ""
                return ack
            }
        }
        agendaRefusals = []
        let (refData, refStatus, refError) = await rawRequest(
            "GET",
            "elder_event_refusals?elder_id=in.(\(ids))"
                + "&select=event_id,elder_id,version_at,reason&order=refused_at.desc&limit=1000",
            body: nil)
        if refError == nil, (200..<300).contains(refStatus) {
            agendaRefusals = Self.rows(refData).compactMap { row in
                guard let eventId = row["event_id"] as? String, !eventId.isEmpty
                else { return nil }
                var refusal = AgendaCore.Refusal()
                refusal.eventId = eventId
                refusal.elderId = row["elder_id"] as? String ?? ""
                refusal.versionAt = (row["version_at"] as? NSNumber)?.int64Value ?? 0
                refusal.reason = row["reason"] as? String ?? ""
                return refusal
            }
        }
    }

    /// Cambios de agenda pendientes de enviar para este mayor.
    func agendaPendingFor(_ elderId: String) -> [AgendaQueue.Op] {
        AgendaQueue.forElder(agendaQueue, elderId: elderId)
    }

    /// Último cambio pendiente de esta cita, o nil si no hay ninguno.
    func agendaPendingForEvent(_ eventId: String) -> AgendaQueue.Op? {
        AgendaQueue.lastFor(agendaQueue, eventId: eventId)
    }

    /// Avisos de agenda sin leer (conflicto/rechazo) de este mayor.
    func agendaNoticesFor(_ elderId: String) -> [AgendaQueue.Notice] {
        agendaNotices.filter { $0.elderId == elderId }
    }

    /// Crear o cambiar una cita (docs/AGENDA.md §4). El cambio se
    /// apunta primero en la cola de este iPhone (persistida) y se
    /// intenta enviar enseguida: crear es POST con ignore-duplicates
    /// (si la respuesta se perdió, no se pisa); cambiar es PATCH
    /// condicionado al updated_at leído, con versión estrictamente
    /// mayor que la de la nube, la pendiente y la del refusal. Sin
    /// red queda pendiente y se dice tal cual: nunca se finge
    /// guardado. Cero filas = la nube cambió antes: conflicto con
    /// aviso, nunca se pisa. Espejo de Android (#267).
    func saveAgendaEvent(_ draft: AgendaCore.Event, isNew: Bool) {
        guard isCloudConfigured else {
            showToast("Conecta la nube para apuntar citas: sin ella su móvil no las vería.",
                      kind: .warning)
            return
        }
        var event = draft
        if isNew && event.id.isEmpty {
            event.id = AgendaCore.newId(elderId: event.elderId)
        }
        do {
            _ = try AgendaCore.eventPayload(event, versionAt: 1)
        } catch let problem as AgendaProblem {
            showToast(problem.message, kind: .warning)
            return
        } catch {
            showToast("No se pudo preparar la cita.", kind: .warning)
            return
        }
        let beforeSave = agendaQueue
        let result = AgendaQueue.enqueueSave(
            queue: &agendaQueue, draft: event, isNew: isNew,
            nowMs: Int64(Date().timeIntervalSince1970 * 1000),
            knownVersionAt: knownAgendaVersion(event.id),
            inFlightOpIds: Array(agendaInFlight),
            newOpId: UUID().uuidString.lowercased())
        if result.action == .full {
            showToast("Hay demasiados cambios de agenda pendientes de enviar ("
                      + "\(AgendaQueue.maxPending)). Conéctate para que salgan antes de apuntar más.",
                      kind: .warning)
            return
        }
        if !persistAgendaQueue() {
            agendaQueue = beforeSave
            showToast("No se pudo guardar el cambio en este móvil, así que no ha quedado apuntado.",
                      kind: .warning)
            return
        }
        flushAgendaQueueSoon()
    }

    /// Borrar = tombstone preparado al pulsar, encolado y enviado
    /// tal cual (§4).
    func deleteAgendaEvent(_ event: AgendaCore.Event) {
        guard isCloudConfigured else {
            showToast("Conecta la nube para borrar citas.",
                      kind: .warning)
            return
        }
        let beforeDelete = agendaQueue
        let result = AgendaQueue.enqueueDelete(
            queue: &agendaQueue, event: event,
            nowMs: Int64(Date().timeIntervalSince1970 * 1000),
            knownVersionAt: knownAgendaVersion(event.id),
            inFlightOpIds: Array(agendaInFlight),
            newOpId: UUID().uuidString.lowercased())
        if result.action == .full {
            showToast("Hay demasiados cambios de agenda pendientes de enviar ("
                      + "\(AgendaQueue.maxPending)). Conéctate para que salgan antes de borrar más.",
                      kind: .warning)
            return
        }
        if !persistAgendaQueue() {
            agendaQueue = beforeDelete
            showToast("No se pudo guardar el borrado en este móvil, así que no ha quedado apuntado.",
                      kind: .warning)
            return
        }
        if result.action == .droppedCreate {
            showToast("Cita descartada: aún no había salido de este móvil.")
            return
        }
        if result.action == .alreadyDeleting {
            showToast(AgendaQueue.queuedToast(.delete), kind: .info)
            return
        }
        flushAgendaQueueSoon()
    }

    /// Mayor version_at conocido fuera de la cola: nube y refusal (§4).
    private func knownAgendaVersion(_ eventId: String) -> Int64 {
        var known: Int64 = 0
        for event in agendaEvents where event.id == eventId {
            known = max(known, event.versionAt)
        }
        if let refusal = agendaRefusalFor(eventId) {
            known = max(known, refusal.versionAt)
        }
        return known
    }

    /// Descarta un cambio pendiente (y los encadenados tras él de la
    /// misma cita).
    func discardAgendaPending(_ opId: String) {
        guard let target = agendaQueue.first(where: { $0.opId == opId })
        else { return }
        if agendaInFlight.contains(opId) {
            showToast("Ese cambio se está enviando ahora mismo; espera a que termine.",
                      kind: .info)
            return
        }
        let eventId = target.event.id
        var seen = false
        agendaQueue.removeAll { op in
            if op.opId == opId { seen = true }
            return seen && op.event.id == eventId
        }
        _ = persistAgendaQueue()
        showToast("Cambio pendiente descartado. No se ha enviado nada.",
                  kind: .info)
    }

    func dismissAgendaNotice(_ noticeId: String) {
        agendaNotices.removeAll { $0.noticeId == noticeId }
        _ = persistAgendaQueue()
    }

    // MARK: Envío de la cola: en orden, parando al primer fallo de red

    private struct AgendaSendOutcome {
        let opId: String
        let kind: AgendaQueue.Kind
        let title: String
        let elderId: String
        let eventId: String
        var verdict: AgendaQueue.Verdict = .keepRetry
        var noticeMessage = ""

        init(_ op: AgendaQueue.Op) {
            opId = op.opId
            kind = op.kind
            title = op.event.title
            elderId = op.event.elderId
            eventId = op.event.id
        }
    }

    func flushAgendaQueueSoon() {
        Task { await flushAgendaQueue() }
    }

    /// Intenta enviar los pendientes en orden. Se llama al apuntar un
    /// cambio y en cada refresco (antes de leer, para que la lectura
    /// ya lo refleje).
    func flushAgendaQueue() async {
        guard !agendaFlushing, !agendaQueue.isEmpty,
              isCloudConfigured else { return }
        agendaFlushing = true
        defer { agendaFlushing = false }
        var batch: [AgendaQueue.Op] = []
        for index in agendaQueue.indices {
            // Marcar intentado antes de salir: si la app muere con la
            // respuesta en el aire, al volver no se fusionará encima
            // de una escritura que pudo llegar (se encadenará, §4).
            agendaQueue[index].attempted = true
            agendaQueue[index].attemptedVersionAt =
                agendaQueue[index].versionAt
            batch.append(agendaQueue[index])
            agendaInFlight.insert(agendaQueue[index].opId)
        }
        _ = persistAgendaQueue()
        let identity = cloudIdentityGeneration
        let url = supabaseUrl
        var outcomes: [AgendaSendOutcome] = []
        for op in batch {
            let outcome = await sendAgendaOp(op)
            outcomes.append(outcome)
            // Sin red o sin la 023, el resto esperaría lo mismo:
            // parar aquí (un solo timeout por intento).
            if outcome.verdict == .keepOffline
                || outcome.verdict == .keepUnavailable {
                break
            }
        }
        for op in batch { agendaInFlight.remove(op.opId) }
        if identity != cloudIdentityGeneration || url != supabaseUrl {
            // La nube cambió mientras se enviaba: la cola ya es de
            // otra identidad (o se limpió); no aplicar resultados
            // viejos.
            return
        }
        let (progress, needRefresh) =
            applyAgendaSendOutcomes(outcomes)
        if needRefresh && !isRefreshing {
            await refresh()
        }
        // Encadenados que esperaban a un op que acaba de salir.
        if progress && !agendaQueue.isEmpty {
            agendaFlushing = false
            await flushAgendaQueue()
            agendaFlushing = true
        }
    }

    private func applyAgendaSendOutcomes(
        _ outcomes: [AgendaSendOutcome]) -> (progress: Bool,
                                             needRefresh: Bool) {
        var progress = false
        var needRefresh = false
        for outcome in outcomes {
            guard let index = agendaQueue.firstIndex(
                where: { $0.opId == outcome.opId }) else {
                continue // descartado mientras se enviaba
            }
            agendaQueue[index].attempted = true
            agendaQueue[index].attemptedVersionAt =
                agendaQueue[index].versionAt
            switch outcome.verdict {
            case .done:
                agendaQueue.remove(at: index)
                progress = true
                needRefresh = true
                showToast(AgendaQueue.sentToast(outcome.kind))
            case .rejected:
                agendaQueue.remove(at: index)
                progress = true
                needRefresh = true
                addAgendaNotice(outcome)
                showToast("«\(outcome.title)»: \(outcome.noticeMessage)",
                          kind: .warning)
            case .keepUnavailable:
                agendaStatus = "unavailable"
                announcePending(at: index)
            case .keepOffline, .keepRetry:
                announcePending(at: index)
            }
        }
        // Todo lo que sigue pendiente merece el aviso la primera
        // vez: también lo que ni se intentó (tras parar por red/023)
        // y lo apuntado mientras este lote estaba en vuelo.
        for index in agendaQueue.indices {
            announcePending(at: index)
        }
        _ = persistAgendaQueue()
        return (progress, needRefresh)
    }

    private func announcePending(at index: Int) {
        guard agendaQueue.indices.contains(index),
              !agendaQueue[index].announcedPending else { return }
        agendaQueue[index].announcedPending = true
        showToast(AgendaQueue.queuedToast(agendaQueue[index].kind),
                  kind: .info)
    }

    private func addAgendaNotice(_ outcome: AgendaSendOutcome) {
        var notice = AgendaQueue.Notice()
        notice.noticeId = UUID().uuidString.lowercased()
        notice.elderId = outcome.elderId
        notice.eventId = outcome.eventId
        notice.title = outcome.title
        notice.message = outcome.noticeMessage
        notice.atMs = Int64(Date().timeIntervalSince1970 * 1000)
        agendaNotices.append(notice)
        while agendaNotices.count > 50 { agendaNotices.removeFirst() }
    }

    /// Red: manda un op y clasifica. Nunca pisa sin mirar (§4).
    private func sendAgendaOp(
        _ op: AgendaQueue.Op) async -> AgendaSendOutcome {
        var outcome = AgendaSendOutcome(op)
        if op.kind == .create {
            let body: [String: Any]
            do {
                body = try AgendaCore.eventPayload(
                    op.event, versionAt: op.versionAt)
            } catch let problem as AgendaProblem {
                outcome.verdict = .rejected
                outcome.noticeMessage =
                    "El cambio pendiente no se puede enviar: "
                    + problem.message
                return outcome
            } catch {
                outcome.verdict = .rejected
                outcome.noticeMessage =
                    "El cambio pendiente no se puede enviar."
                return outcome
            }
            let (data, status, error) = await rawRequest(
                "POST", AgendaCore.createPath(), body: body,
                prefer: AgendaCore.createPrefer)
            outcome.verdict = AgendaQueue.classify(
                status: error != nil ? 0 : status,
                body: Self.bodyString(data))
            if outcome.verdict == .done && Self.rows(data).isEmpty {
                // Ya existía (respuesta perdida): solo vale si es
                // esta versión con este contenido; si no, conflicto.
                guard let row = await fetchAgendaRow(op.event.id) else {
                    outcome.verdict = .keepRetry
                    return outcome
                }
                if Self.int64(row["version_at"]) == op.versionAt
                    && Self.agendaRowMatches(row, op.event) {
                    outcome.verdict = .done
                } else {
                    outcome.verdict = .rejected
                    outcome.noticeMessage =
                        AgendaQueue.conflictMessage(op.kind)
                }
            }
            if outcome.verdict == .rejected
                && outcome.noticeMessage.isEmpty {
                outcome.noticeMessage = AgendaQueue.rejectionMessage(
                    code: AgendaQueue.errorCode(Self.bodyString(data)),
                    status: status,
                    cloudMessage: Self.cloudMessage(data))
            }
            return outcome
        }
        // UPDATE / DELETE: PATCH condicionado. Encadenado (sin
        // updated_at leído): primero leer la fila y exigir la
        // versión esperada.
        var baseUpdatedAt = op.baseUpdatedAt
        if baseUpdatedAt.isEmpty {
            guard let row = await fetchAgendaRow(op.event.id) else {
                outcome.verdict = .keepRetry
                return outcome
            }
            if let settled = settleAgainstRow(op, outcome, row) {
                return settled
            }
            if Self.int64(row["version_at"]) != op.baseVersionAt {
                outcome.verdict = .rejected
                outcome.noticeMessage =
                    AgendaQueue.conflictMessage(op.kind)
                return outcome
            }
            baseUpdatedAt = row["updated_at"] as? String ?? ""
        }
        return await patchAgendaOp(op, outcome,
                                   baseUpdatedAt: baseUpdatedAt,
                                   mayRetryOwnWrite: true)
    }

    private func patchAgendaOp(
        _ op: AgendaQueue.Op, _ outcomeIn: AgendaSendOutcome,
        baseUpdatedAt: String,
        mayRetryOwnWrite: Bool) async -> AgendaSendOutcome {
        var outcome = outcomeIn
        let body: [String: Any]
        if op.kind == .delete {
            body = AgendaCore.deletePayload(versionAt: op.versionAt)
        } else {
            do {
                body = try AgendaCore.eventPayload(
                    op.event, versionAt: op.versionAt)
            } catch let problem as AgendaProblem {
                outcome.verdict = .rejected
                outcome.noticeMessage =
                    "El cambio pendiente no se puede enviar: "
                    + problem.message
                return outcome
            } catch {
                outcome.verdict = .rejected
                outcome.noticeMessage =
                    "El cambio pendiente no se puede enviar."
                return outcome
            }
        }
        let path = AgendaCore.patchPath(eventId: op.event.id,
                                        updatedAtRead: baseUpdatedAt)
        let (data, status, error) = await rawRequest(
            "PATCH", path, body: body, prefer: "return=representation")
        outcome.verdict = AgendaQueue.classify(
            status: error != nil ? 0 : status,
            body: Self.bodyString(data))
        if outcome.verdict == .rejected {
            outcome.noticeMessage = AgendaQueue.rejectionMessage(
                code: AgendaQueue.errorCode(Self.bodyString(data)),
                status: status,
                cloudMessage: Self.cloudMessage(data))
            return outcome
        }
        guard outcome.verdict == .done else { return outcome }
        let rows = Self.rows(data)
        if rows.count == 1 {
            let row = rows[0]
            let deletedOk = op.kind != .delete
                || !(row["active"] as? Bool ?? true)
            if Self.int64(row["version_at"]) == op.versionAt
                && deletedOk {
                outcome.verdict = .done
            } else {
                // Respondió una fila pero no es la que mandamos.
                outcome.verdict = .keepRetry
            }
            return outcome
        }
        // Cero filas: la fila cambió antes (o nuestra respuesta se
        // perdió).
        guard let row = await fetchAgendaRow(op.event.id) else {
            outcome.verdict = .keepRetry
            return outcome
        }
        if let settled = settleAgainstRow(op, outcome, row) {
            return settled
        }
        if mayRetryOwnWrite && op.attemptedVersionAt > 0
            && op.attemptedVersionAt < op.versionAt
            && Self.int64(row["version_at"]) == op.attemptedVersionAt
            && (row["active"] as? Bool ?? true) {
            // Es nuestra propia escritura anterior (se fusionó un
            // cambio más encima): reintentar condicionado a la fila
            // que hay ahora.
            return await patchAgendaOp(
                op, outcome,
                baseUpdatedAt: row["updated_at"] as? String ?? "",
                mayRetryOwnWrite: false)
        }
        outcome.verdict = .rejected
        outcome.noticeMessage = AgendaQueue.conflictMessage(op.kind)
        return outcome
    }

    /// Si la fila de la nube ya refleja este op (respuesta perdida)
    /// o ya no existe, devuelve el resultado cerrado; si no, nil.
    private func settleAgainstRow(
        _ op: AgendaQueue.Op, _ outcomeIn: AgendaSendOutcome,
        _ row: [String: Any]) -> AgendaSendOutcome? {
        var outcome = outcomeIn
        if row.isEmpty {
            outcome.verdict = .rejected
            outcome.noticeMessage = AgendaQueue.goneMessage(op.kind)
            return outcome
        }
        let rowVersion = Self.int64(row["version_at"])
        let active = row["active"] as? Bool ?? true
        if op.kind == .delete && !active
            && rowVersion >= op.versionAt {
            outcome.verdict = .done
            return outcome
        }
        if op.kind == .update && active
            && rowVersion == op.versionAt
            && Self.agendaRowMatches(row, op.event) {
            outcome.verdict = .done
            return outcome
        }
        if !active && op.kind == .update {
            outcome.verdict = .rejected
            outcome.noticeMessage = AgendaQueue.goneMessage(op.kind)
            return outcome
        }
        return nil
    }

    /// Lee una fila de elder_events (también borrada); nil si no se
    /// pudo, [:] si no existe.
    private func fetchAgendaRow(
        _ eventId: String) async -> [String: Any]? {
        let (data, status, error) = await rawRequest(
            "GET",
            "elder_events?id=eq.\(eventId)"
                + "&select=id,elder_id,title,place,event_date,"
                + "event_time,repeat,remind_day_before,remind_same_day,"
                + "lead_minutes,version_at,updated_at,active&limit=1",
            body: nil)
        guard error == nil, (200..<300).contains(status) else {
            return nil
        }
        return Self.rows(data).first ?? [:]
    }

    private static func agendaRowMatches(
        _ row: [String: Any], _ event: AgendaCore.Event) -> Bool {
        let rowTime = AgendaCore.timeHmFromRow(
            row["event_time"] as? String)
        return (row["elder_id"] as? String ?? "") == event.elderId
            && (row["title"] as? String ?? "")
                == event.title.trimmingCharacters(
                    in: .whitespacesAndNewlines)
            && (row["place"] as? String ?? "")
                == event.place.trimmingCharacters(
                    in: .whitespacesAndNewlines)
            && (row["event_date"] as? String ?? "") == event.dateIso
            && rowTime == event.timeHm
            && (row["repeat"] as? String ?? "") == event.repeatKind
            && (row["remind_day_before"] as? Bool ?? true)
                == event.remindDayBefore
            && (row["remind_same_day"] as? Bool ?? true)
                == event.remindSameDay
            && ((row["lead_minutes"] as? NSNumber)?.intValue ?? 60)
                == event.leadMinutes
    }

    private static func int64(_ value: Any?) -> Int64 {
        (value as? NSNumber)?.int64Value ?? 0
    }

    private static func bodyString(_ data: Data?) -> String {
        guard let data else { return "" }
        return String(data: data, encoding: .utf8) ?? ""
    }

    /// «: mensaje» de un error de PostgREST, acortado, o "".
    private static func cloudMessage(_ data: Data?) -> String {
        guard let data,
              let object = (try? JSONSerialization.jsonObject(
                with: data)) as? [String: Any],
              var message = (object["message"] as? String)?
                .trimmingCharacters(in: .whitespacesAndNewlines),
              !message.isEmpty
        else { return "" }
        if message.hasSuffix(".") { message.removeLast() }
        if message.count > 80 {
            message = String(message.prefix(79)) + "…"
        }
        return ": " + message
    }

    // MARK: Persistencia de la cola (atada a la identidad de la nube)

    private var agendaIdentity: String {
        supabaseUrl + "|" + authEmail
    }

    /// Guarda cola y avisos ahora mismo; false si no se pudo.
    @discardableResult
    private func persistAgendaQueue() -> Bool {
        let root: [String: Any] = [
            "identity": agendaIdentity,
            "ops": agendaQueue.map(Self.agendaOpToJson),
            "notices": agendaNotices.map { notice in
                [
                    "notice_id": notice.noticeId,
                    "elder_id": notice.elderId,
                    "event_id": notice.eventId,
                    "title": notice.title,
                    "message": notice.message,
                    "at_ms": NSNumber(value: notice.atMs),
                ] as [String: Any]
            },
        ]
        guard JSONSerialization.isValidJSONObject(root),
              let data = try? JSONSerialization.data(withJSONObject: root)
        else { return false }
        UserDefaults.standard.set(data, forKey: "agenda_queue")
        return true
    }

    private static func agendaOpToJson(
        _ op: AgendaQueue.Op) -> [String: Any] {
        let event = op.event
        return [
            "op_id": op.opId,
            "kind": op.kind.rawValue,
            "version_at": NSNumber(value: op.versionAt),
            "base_updated_at": op.baseUpdatedAt,
            "base_version_at": NSNumber(value: op.baseVersionAt),
            "queued_at_ms": NSNumber(value: op.queuedAtMs),
            "attempted": op.attempted,
            "attempted_version_at":
                NSNumber(value: op.attemptedVersionAt),
            "announced_pending": op.announcedPending,
            "event": [
                "id": event.id,
                "elder_id": event.elderId,
                "title": event.title,
                "place": event.place,
                "event_date": event.dateIso,
                "event_time": event.timeHm.map { $0 as Any }
                    ?? NSNull(),
                "repeat": event.repeatKind,
                "remind_day_before": event.remindDayBefore,
                "remind_same_day": event.remindSameDay,
                "lead_minutes": event.leadMinutes,
                "version_at": NSNumber(value: event.versionAt),
                "updated_at": event.updatedAt,
            ] as [String: Any],
        ]
    }

    private func loadAgendaQueue() {
        agendaQueue = []
        agendaNotices = []
        guard let data = UserDefaults.standard.data(
            forKey: "agenda_queue") else { return }
        if !isCloudConfigured {
            // Nube desconectada: los pendientes quedan guardados,
            // ocultos, para cuando se vuelva a conectar la misma
            // cuenta.
            return
        }
        guard let root = (try? JSONSerialization.jsonObject(
            with: data)) as? [String: Any] else { return }
        if agendaIdentity != (root["identity"] as? String ?? "") {
            // Otra nube u otra cuenta: esos cambios no son de esta
            // familia.
            UserDefaults.standard.removeObject(forKey: "agenda_queue")
            return
        }
        for raw in (root["ops"] as? [[String: Any]] ?? [])
        where agendaQueue.count < AgendaQueue.maxPending {
            if let op = Self.agendaOpFromJson(raw),
               AgendaQueue.opLooksValid(op) {
                agendaQueue.append(op)
            }
        }
        for raw in root["notices"] as? [[String: Any]] ?? [] {
            var notice = AgendaQueue.Notice()
            notice.noticeId = raw["notice_id"] as? String ?? ""
            notice.elderId = raw["elder_id"] as? String ?? ""
            notice.eventId = raw["event_id"] as? String ?? ""
            notice.title = raw["title"] as? String ?? ""
            notice.message = raw["message"] as? String ?? ""
            notice.atMs = Self.int64(raw["at_ms"])
            if !notice.noticeId.isEmpty && !notice.message.isEmpty {
                agendaNotices.append(notice)
            }
        }
    }

    private static func agendaOpFromJson(
        _ raw: [String: Any]) -> AgendaQueue.Op? {
        guard let kind = AgendaQueue.kindFromName(
                raw["kind"] as? String ?? ""),
              let ev = raw["event"] as? [String: Any]
        else { return nil }
        var op = AgendaQueue.Op()
        op.opId = raw["op_id"] as? String ?? ""
        op.kind = kind
        op.versionAt = int64(raw["version_at"])
        op.baseUpdatedAt = raw["base_updated_at"] as? String ?? ""
        op.baseVersionAt = int64(raw["base_version_at"])
        op.queuedAtMs = int64(raw["queued_at_ms"])
        op.attempted = raw["attempted"] as? Bool ?? false
        op.attemptedVersionAt = int64(raw["attempted_version_at"])
        op.announcedPending = raw["announced_pending"] as? Bool ?? false
        var event = AgendaCore.Event()
        event.id = ev["id"] as? String ?? ""
        event.elderId = ev["elder_id"] as? String ?? ""
        event.title = ev["title"] as? String ?? ""
        event.place = ev["place"] as? String ?? ""
        event.dateIso = ev["event_date"] as? String ?? ""
        event.timeHm = ev["event_time"] as? String
        event.repeatKind = ev["repeat"] as? String ?? "none"
        event.remindDayBefore = ev["remind_day_before"] as? Bool ?? true
        event.remindSameDay = ev["remind_same_day"] as? Bool ?? true
        event.leadMinutes =
            (ev["lead_minutes"] as? NSNumber)?.intValue ?? 60
        event.versionAt = int64(ev["version_at"])
        event.updatedAt = ev["updated_at"] as? String ?? ""
        op.event = event
        return op
    }

    /// Limpia cola y avisos (otra identidad o vuelta a ejemplo).
    @discardableResult
    private func clearAgendaQueue() -> Int {
        let dropped = agendaQueue.count
        agendaQueue = []
        agendaNotices = []
        UserDefaults.standard.removeObject(forKey: "agenda_queue")
        return dropped
    }

    // MARK: Volumen mínimo (026, tras flag apagado)

    func volumeLevelsFor(
        _ elderId: String) -> RemoteVolumeCard.Levels? {
        volumeLevels[elderId]
    }

    func volumeNoticesFor(_ elderId: String) -> [String] {
        volumeNoticeTexts[elderId] ?? []
    }

    /// Lectura en el refresco, solo con el flag encendido: apagado,
    /// ni se pide (docs/VOLUMEN_REMOTO.md). Sin la 026, 404 y el
    /// estado queda «unavailable», sin romper nada.
    private func refreshVolume(ids: String,
                               realIds: Set<String>) async {
        guard RemoteVolumeCard.enabled else { return }
        let (data, status, error) = await rawRequest(
            "GET",
            "elder_volume_settings?elder_id=in.(\(ids))"
                + "&select=elder_id,ring_pct,call_pct,media_pct,updated_at",
            body: nil)
        if status == 404 {
            volumeStatus = "unavailable"
            return
        }
        guard error == nil, (200..<300).contains(status) else {
            volumeStatus = "error"
            return
        }
        volumeStatus = "loaded"
        volumeLevels = [:]
        for row in Self.rows(data) {
            guard let elderId = row["elder_id"] as? String,
                  realIds.contains(elderId),
                  let levels = RemoteVolumeCard.levelsFromRow(
                    ring: (row["ring_pct"] as? NSNumber)?.intValue ?? 100,
                    call: (row["call_pct"] as? NSNumber)?.intValue ?? 100,
                    media: (row["media_pct"] as? NSNumber)?.intValue
                        ?? 100)
            else { continue }
            volumeLevels[elderId] = levels
        }
        volumeNoticeTexts = [:]
        let (noticeData, noticeStatus, noticeError) = await rawRequest(
            "GET",
            "elder_volume_notices?elder_id=in.(\(ids))&kind=eq.forced"
                + "&select=elder_id,kind,grp,day,count"
                + "&order=day.desc&limit=60",
            body: nil)
        if noticeError == nil, (200..<300).contains(noticeStatus) {
            for row in Self.rows(noticeData) {
                guard let elderId = row["elder_id"] as? String,
                      !elderId.isEmpty else { continue }
                var texts = volumeNoticeTexts[elderId] ?? []
                if texts.count < 5 {
                    texts.append(RemoteVolumeCard.forcedNoticeText(
                        grp: row["grp"] as? String ?? "",
                        count: (row["count"] as? NSNumber)?.intValue
                            ?? 1))
                    volumeNoticeTexts[elderId] = texts
                }
            }
        }
    }

    /// Guarda los mínimos de volumen (upsert elder_volume_settings,
    /// solo admin por RLS). Con el flag apagado no se envía nada.
    func saveVolumeLevels(elderId: String,
                          levels: RemoteVolumeCard.Levels) {
        guard RemoteVolumeCard.enabled else { return }
        guard isCloudConfigured else {
            showToast("Conecta la nube para cambiar el volumen mínimo.",
                      kind: .warning)
            return
        }
        guard let body = RemoteVolumeCard.settingsBody(
            elderId: elderId, levels: levels) else {
            showToast("Esos niveles están bajo el suelo de seguridad.",
                      kind: .warning)
            return
        }
        Task {
            let (data, status, error) = await rawRequest(
                "POST", "elder_volume_settings?on_conflict=elder_id",
                body: body,
                prefer: "resolution=merge-duplicates,return=minimal")
            if let error {
                showToast("No se pudo guardar el volumen: \(error)",
                          kind: .warning)
                return
            }
            if status == 404 {
                volumeStatus = "unavailable"
                showToast("El volumen mínimo aún no está en esta nube (falta la migración 026).",
                          kind: .warning)
                return
            }
            guard (200..<300).contains(status) else {
                showToast("La nube no aceptó el volumen: HTTP \(status)"
                          + Self.cloudMessage(data)
                          + ". Solo un admin de la familia puede cambiarlo.",
                          kind: .warning)
                return
            }
            showToast("Volumen mínimo guardado. Su móvil lo recoge en unos minutos.")
            await refresh()
        }
    }

    // MARK: Toasts

    func showToast(_ text: String, kind: Toast.Kind = .success) {
        toast = Toast(text: text, kind: kind)
        toastTask?.cancel()
        toastTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 4_500_000_000)
            guard !Task.isCancelled else { return }
            self?.toast = nil
        }
    }

    /// Tells the family honestly where a change ended up.
    private func report(_ outcome: SyncOutcome, what: String, elder: String) {
        switch outcome {
        case .local:
            showToast("\(what) en este iPhone. Aún no llega al móvil de \(elder): falta conectar la nube.", kind: .info)
        case .sent:
            showToast("\(what). Enviado al móvil de \(elder) (al instante si tiene la pantalla encendida).", kind: .success)
        case .failed(let why):
            showToast("\(what) en este iPhone, pero la nube no lo aceptó: \(why)", kind: .warning)
        }
    }

    // MARK: Cloud

    /// Guarda dirección, clave pública y login de Supabase Auth (espejo de la app Android).
    /// Email/password vacíos mantienen el modo legado contra una nube antigua sin RLS.
    func saveCloudCredentials(url: String, key: String, email: String, password: String) async {
        var trimmed = url.trimmingCharacters(in: .whitespacesAndNewlines)
        while trimmed.hasSuffix("/") { trimmed.removeLast() }
        if trimmed.hasSuffix("/rest/v1") { trimmed = String(trimmed.dropLast("/rest/v1".count)) }
        if !trimmed.isEmpty && !trimmed.contains("://") { trimmed = "https://" + trimmed }
        let e = email.trimmingCharacters(in: .whitespacesAndNewlines)
        let p = password.trimmingCharacters(in: .whitespacesAndNewlines)
        let loginChanged = trimmed != supabaseUrl || e != authEmail || p != authPassword
        let newKey = key.trimmingCharacters(in: .whitespacesAndNewlines)
        if loginChanged || newKey != supabaseKey { clearExpiredNotices() }
        if trimmed != supabaseUrl || e != authEmail {
            // El token registrado era de la nube/cuenta anterior (028).
            UserDefaults.standard.removeObject(forKey: "push_token_hash")
            // Otra nube u otra cuenta: los pendientes de agenda son
            // de la familia anterior y no deben salir hacia esta.
            let droppedAgenda = clearAgendaQueue()
            if droppedAgenda > 0 {
                showToast("Se descartaron \(droppedAgenda) cambios de agenda pendientes "
                          + "de la cuenta anterior: no se han enviado a esta nube.",
                          kind: .warning)
            }
        }
        supabaseUrl = trimmed
        supabaseKey = newKey
        cloudElderColumns = nil // puede ser otra nube: se reaprende en el próximo refresco
        authEmail = e
        authPassword = p
        UserDefaults.standard.set(supabaseUrl, forKey: "supabase_url")
        UserDefaults.standard.set(supabaseKey, forKey: "supabase_key")
        UserDefaults.standard.set(authEmail, forKey: "auth_email")
        Keychain.write(authPassword, account: "auth_password", clearingDefaults: .standard)
        // Pendientes guardados de esta misma cuenta (p. ej. tras
        // desconectar).
        if agendaQueue.isEmpty && agendaNotices.isEmpty {
            loadAgendaQueue()
        }
        // Cambiar el login invalida la sesión guardada: la próxima llamada entra de nuevo.
        if loginChanged { signOutAuthSession() }
        guard isCloudConfigured else { cloud = .notConfigured; return }
        maybeRegisterPushToken()
        if case .ok = await testConnection() {
            await uploadLocalWork(announce: true)
            await refresh()
        }
    }

    func disconnectCloud() {
        UserDefaults.standard.removeObject(forKey: "push_token_hash")
        clearExpiredNotices()
        supabaseUrl = ""
        supabaseKey = ""
        authEmail = ""
        authPassword = ""
        UserDefaults.standard.removeObject(forKey: "supabase_url")
        UserDefaults.standard.removeObject(forKey: "supabase_key")
        UserDefaults.standard.removeObject(forKey: "auth_email")
        Keychain.delete("auth_password")
        signOutAuthSession()
        cloud = .notConfigured
    }

    /// On first connection: the example rows never existed in the cloud, so they go away;
    /// whatever the family added while testing is uploaded so the phone gets it.
    /// Also runs at the start of every refresh to retry writes that did not land; in that
    /// routine case it stays quiet (`announce` false) to avoid a toast every minute.
    private func uploadLocalWork(announce: Bool = false) async {
        contacts.removeAll(where: \.isSample)
        reminders.removeAll(where: \.isSample)
        geofences.removeAll(where: \.isSample)

        var failures = 0
        for c in contacts { if case .failed = await upsert("elder_contacts", Self.payload(c)) { failures += 1 } }
        for r in reminders {
            if case .failed = await upsert("elder_reminders", Self.payload(r)) { failures += 1 }
        }
        for z in geofences { if case .failed = await upsert("elder_geofences", Self.payload(z)) { failures += 1 } }
        await retryPendingDeletes()

        if announce {
            if failures > 0 {
                showToast("Conectado, pero \(failures) cosas no se pudieron subir. Revisa las reglas de acceso de Supabase.", kind: .warning)
            } else {
                showToast("Conectado. Se quitaron los datos de ejemplo y se subió lo que añadiste.", kind: .success)
            }
        }
    }

    @discardableResult
    func testConnection() async -> CloudState {
        guard isCloudConfigured else { cloud = .notConfigured; return cloud }
        let (_, status, error) = await rawRequest("GET", "elders?select=id&limit=1", body: nil)
        if let error {
            cloud = .failed(error)
        } else if status == 401 || status == 403 {
            cloud = .failed("la clave no es válida (HTTP \(status)).")
        } else if status == 404 {
            cloud = .failed("no existe la tabla «elders»: falta aplicar la migración.")
        } else if !(200..<300).contains(status) {
            cloud = .failed("HTTP \(status).")
        } else {
            // Una familia sin mayores también es una respuesta válida (H6): la UI
            // muestra su estado vacío en vez de dar la conexión por rota.
            cloud = .ok(Date())
        }
        return cloud
    }

    /// Pulls what the phones and other family members wrote. Merges by id, never deletes
    /// local data on an empty answer, and leaves alone what is still waiting to be sent.
    func refresh() async {
        guard isCloudConfigured else { cloud = .notConfigured; return }
        if isRefreshing { return }
        isRefreshing = true
        defer { isRefreshing = false }
        let noticeGeneration = noticeCloudGeneration

        // Pendientes de agenda primero: el envío sale antes que la
        // lectura y esta ya lo refleja (§4).
        await flushAgendaQueue()
        // Ajustes que no llegaron a la nube (fallo anterior o
        // guardados antes de reiniciar) van antes de leer; mientras
        // tanto refresh no los pisa (blockedElderFields).
        for elderId in Array(pendingElderFields.keys)
        where elders.contains(where: { $0.id == elderId }) {
            elderPushTasks[elderId]?.cancel()
            await pushElderFields(elderId)
        }

        // Reintenta lo que quedó a medias antes de leer: ninguna escritura de este iPhone
        // debe perderse porque la nube aún no la tenía.
        await uploadLocalWork()

        // 1. H6: la lista de mayores se descubre primero; es la fuente de la verdad.
        let (elderData, elderStatus, elderError) = await rawRequest(
            "GET", "elders?select=id,family_id,name,age,device_user_id,show_radio_tile,show_bank_tile,show_whatsapp_tile,auto_speakerphone,block_unknown_callers,doctor_window_until,created_at,profile,profile_overrides,profile_chosen_at,profile_version,consent_at,consent_text_version,return_home_mode,return_home_delay_min,whatsapp_open_mode,allow_elder_alarms,max_elder_alarms,med_escalation_enabled&order=created_at.asc,id.asc", body: nil)
        if let elderError { cloud = .failed(elderError); return }
        guard (200..<300).contains(elderStatus) else {
            cloud = .failed("HTTP \(elderStatus) al leer los mayores.")
            return
        }

        if let first = Self.rows(elderData).first {
            // secret_family_word no viaja en la fila (025) pero sigue
            // escribible por PATCH de admin.
            cloudElderColumns = Set(first.keys).union(["secret_family_word"])
        }
        // Palabra secreta por RPC (025): solo admin la recibe; viewer {}.
        // Si la RPC no existe (nube sin 025) se conserva el valor local.
        let (wordsData, wordsStatus, _) = await rawRequest(
            "POST", "rpc/lazarillo_secret_family_words", body: [:])
        var secretWords: [String: String]? = nil
        if (200..<300).contains(wordsStatus), let wordsData,
           let parsed = (try? JSONSerialization.jsonObject(with: wordsData)) as? [String: String] {
            secretWords = parsed
        }
        let previous = Dictionary(elders.map { ($0.id, $0) }, uniquingKeysWith: { _, last in last })
        var discovered: [ElderProfile] = []
        for row in Self.rows(elderData) {
            guard let id = row["id"] as? String, !id.isEmpty else { continue }
            var elder = previous[id] ?? ElderProfile(
                id: id, name: row["name"] as? String ?? id, age: 0, phone: "", deviceName: "",
                secretFamilyWord: "", showRadioTile: true, showBankTile: false,
                showWhatsappTile: true, autoSpeakerphone: true, blockUnknownCallers: true,
                doctorWindowUntil: nil, batteryPercent: 0, isCharging: false, inQuietMode: false,
                morningCheckinDate: "", locationName: "", latitude: 0, longitude: 0,
                telemetryUpdatedAt: nil, telemetryIsSample: true)
            Self.mergeElder(row: row, into: &elder, pending: blockedElderFields(id))
            if let secretWords, blockedElderFields(id)["secret_family_word"] == nil {
                elder.secretFamilyWord = secretWords[id] ?? ""
            }
            discovered.append(elder)
        }
        // Con filas se reemplaza/mezcla por id y fuera los seeds; sin filas, lista vacía.
        elders = discovered
        if !elders.contains(where: { $0.id == selectedElderId }) {
            selectedElderId = elders.first?.id ?? ""
        }
        let realIds = Set(elders.map(\.id))
        // Pendientes de mayores que ya no están en esta nube: fuera,
        // para no reintentarlos contra otra familia.
        let pendingBefore = pendingElderFields.count
        pendingElderFields = pendingElderFields.filter {
            realIds.contains($0.key)
        }
        if pendingElderFields.count != pendingBefore { scheduleSave() }
        contacts.removeAll { $0.isSample || !realIds.contains($0.elderId) }
        reminders.removeAll { $0.isSample || !realIds.contains($0.elderId) }
        geofences.removeAll { $0.isSample || !realIds.contains($0.elderId) }

        guard !elders.isEmpty else {
            if noticeGeneration == noticeCloudGeneration { expiredNotices = [] }
            agendaEvents = []
            agendaAcks = []
            agendaRefusals = []
            agendaStatus = ""
            volumeLevels = [:]
            volumeNoticeTexts = [:]
            volumeStatus = ""
            alerts = []
            cloud = .ok(Date())
            return
        }

        let ids = elders.map(\.id).joined(separator: ",")

        let (teleData, teleStatus, teleError) = await rawRequest(
            "GET", "elder_telemetry?elder_id=in.(\(ids))", body: nil)
        if let teleError { cloud = .failed(teleError); return }
        guard (200..<300).contains(teleStatus) else {
            cloud = .failed("HTTP \(teleStatus) al leer el estado.")
            return
        }
        for row in Self.rows(teleData) {
            guard let eid = row["elder_id"] as? String,
                  let i = elders.firstIndex(where: { $0.id == eid }) else { continue }
            if let v = row["battery_percent"] as? Int { elders[i].batteryPercent = v }
            if let v = row["is_charging"] as? Bool { elders[i].isCharging = v }
            if let v = row["in_quiet_mode"] as? Bool { elders[i].inQuietMode = v }
            elders[i].morningCheckinDate = row["morning_checkin_date"] as? String ?? ""
            // A2: el rótulo de "Fuera de casa" se decide al mostrar
            // (exteriorFresco), no aquí.
            elders[i].positionMode = row["position_mode"] as? String
            if let lat = row["latitude"] as? Double, let lon = row["longitude"] as? Double {
                elders[i].latitude = lat
                elders[i].longitude = lon
                elders[i].locationName = "Última posición de su móvil"
                elders[i].hasLiveLocation = true
            } else {
                // The phone clears its position when it has none from the last 30 minutes.
                elders[i].hasLiveLocation = false
            }
            elders[i].telemetryUpdatedAt = (row["updated_at"] as? String).flatMap(Self.parseDate)
            elders[i].telemetryIsSample = false
        }

        let (remData, remStatus, remError) = await rawRequest(
            "GET", "elder_reminders?elder_id=in.(\(ids))&active=eq.true", body: nil)
        for row in Self.rows(remData) {
            guard let rid = row["id"] as? String, !isPendingDelete("elder_reminders", rid) else { continue }
            // Missing antes de la migración 018: every row is then a medicine set by the family.
            let confirmedAt = (row["confirmed_at"] as? String).flatMap(Self.parseDate)
            if let i = reminders.firstIndex(where: { $0.id == rid }) {
                reminders[i].confirmedDate = row["confirmed_date"] as? String ?? ""
                reminders[i].confirmedAt = confirmedAt
                if let v = row["kind"] as? String { reminders[i].kind = v }
                if let v = row["created_by"] as? String { reminders[i].createdBy = v }
                // Ventana 30/60/120 (027); sin la columna, queda la de aquí.
                if let v = row["med_window_min"] as? Int {
                    reminders[i].medWindowMinValue = v
                }
            } else if let eid = row["elder_id"] as? String {
                let kind = row["kind"] as? String
                reminders.append(ElderReminder(
                    id: rid, elderId: eid,
                    timeHm: row["time_hm"] as? String ?? "--:--",
                    title: row["title"] as? String ?? (kind == "alarm" ? "Despertador" : "Medicina"),
                    isFastingAlert: row["is_fasting_alert"] as? Bool ?? false,
                    hasVoiceNote: false, hasBoxPhoto: false,
                    confirmedDate: row["confirmed_date"] as? String ?? "",
                    kind: kind, createdBy: row["created_by"] as? String, confirmedAt: confirmedAt,
                    medWindowMin: row["med_window_min"] as? Int))
            }
        }
        // Alarms she removed on her phone are switched off in the cloud: drop them here too.
        // Only on a good answer, so a failed request never empties the list.
        if remError == nil, (200..<300).contains(remStatus) {
            let active = Set(Self.rows(remData).compactMap { $0["id"] as? String })
            reminders.removeAll { $0.isAlarm && $0.isSetByElder && !active.contains($0.id) }
        }

        let (conData, _, _) = await rawRequest(
            "GET", "elder_contacts?elder_id=in.(\(ids))&order=sort_order.asc", body: nil)
        for row in Self.rows(conData) {
            guard let cid = row["id"] as? String, !isPendingDelete("elder_contacts", cid),
                  let eid = row["elder_id"] as? String, realIds.contains(eid) else { continue }
            if let i = contacts.firstIndex(where: { $0.id == cid }) {
                contacts[i].name = row["name"] as? String ?? contacts[i].name
                contacts[i].relation = row["relation"] as? String ?? contacts[i].relation
                contacts[i].phone = row["phone"] as? String ?? contacts[i].phone
                contacts[i].isSpeedDial = row["is_speed_dial"] as? Bool ?? contacts[i].isSpeedDial
                contacts[i].autoAnswer = row["auto_answer"] as? Bool ?? contacts[i].autoAnswer
                contacts[i].sortOrder = row["sort_order"] as? Int ?? contacts[i].sortOrder
            } else {
                // e.g. a contact saved on the phone itself
                contacts.append(ElderContact(
                    id: cid, elderId: eid,
                    name: row["name"] as? String ?? "Contacto",
                    relation: row["relation"] as? String ?? "Familia",
                    phone: row["phone"] as? String ?? "",
                    isSpeedDial: row["is_speed_dial"] as? Bool ?? false,
                    autoAnswer: row["auto_answer"] as? Bool ?? false,
                    sortOrder: row["sort_order"] as? Int ?? 99))
            }
        }

        let (geoData, _, _) = await rawRequest(
            "GET", "elder_geofences?elder_id=in.(\(ids))", body: nil)
        for row in Self.rows(geoData) {
            guard let gid = row["id"] as? String, !isPendingDelete("elder_geofences", gid),
                  !geofences.contains(where: { $0.id == gid }),
                  let eid = row["elder_id"] as? String, realIds.contains(eid),
                  let lat = row["latitude"] as? Double, let lon = row["longitude"] as? Double else { continue }
            geofences.append(QuietGeofence(
                id: gid, elderId: eid, name: row["name"] as? String ?? "Lugar",
                kind: row["kind"] as? String ?? "church", latitude: lat, longitude: lon,
                radiusMeters: row["radius_m"] as? Double ?? 90))
        }

        // Avisos del AlertEngine (migración 006). Una nube sin la migración responde 404 y
        // no rompe el refresco: se conservan los avisos que ya hubiera.
        let (alertData, alertStatus, alertError) = await rawRequest(
            "GET", "elder_alert_messages?select=id,elder_id,alerta_id,nivel,accion,destinatarios,texto,certeza,prioridad_csi,fall,evidencia_origen,occurred_at,received_at,acknowledged_at,acknowledged_by,resolved_at,resolved_by&order=occurred_at.desc&limit=50", body: nil)
        if alertError == nil && (200..<300).contains(alertStatus) {
            alerts = AlertMessage.parse(Self.rows(alertData))
        }

        if noticeGeneration == noticeCloudGeneration {
            let (history, status, error) = await rawRequest(
                "GET", "elder_expired_notices?select=\(ExpiredNotice.columns)&order=expired_at.desc,id.asc",
                body: nil)
            guard noticeGeneration == noticeCloudGeneration else { return }
            if error == nil && (200..<300).contains(status) {
                expiredNotices = Self.rows(history).compactMap { ExpiredNotice(row: $0) }
                    .filter { realIds.contains($0.elderId) }
                expiredNoticesStatus = "loaded"
            } else {
                expiredNotices = []
                expiredNoticesStatus = status == 404 ? "unavailable" : "error"
            }
        }

        await refreshAgenda(ids: ids, realIds: realIds)
        await refreshVolume(ids: ids, realIds: realIds)

        cloud = .ok(Date())
    }

    /// Aplica una fila de elders respetando lo que aún no se ha enviado desde este iPhone.
    private static func mergeElder(row: [String: Any], into elder: inout ElderProfile,
                                   pending: [String: Any]) {
        func take<T>(_ column: String, _ kp: WritableKeyPath<ElderProfile, T>) {
            guard pending[column] == nil, let v = row[column] as? T else { return }
            elder[keyPath: kp] = v
        }
        take("name", \.name)
        take("age", \.age)
        take("secret_family_word", \.secretFamilyWord)
        take("show_radio_tile", \.showRadioTile)
        take("show_bank_tile", \.showBankTile)
        take("show_whatsapp_tile", \.showWhatsappTile)
        // Si la nube no tiene la migración 018 estas columnas no llegan y quedan los defaults.
        take("allow_elder_alarms", \.allowElderAlarmsValue)
        take("max_elder_alarms", \.maxElderAlarmsValue)
        // Si la nube no tiene la migración 027 esta columna no llega y
        // el escalado queda apagado, como en la nube.
        take("med_escalation_enabled", \.medEscalationEnabledValue)
        take("auto_speakerphone", \.autoSpeakerphone)
        take("block_unknown_callers", \.blockUnknownCallers)
        // Si la nube no tiene la migración 017 estas columnas no llegan y quedan los defaults.
        take("return_home_mode", \.returnHomeModeValue)
        take("return_home_delay_min", \.returnHomeDelayMinValue)
        take("whatsapp_open_mode", \.whatsappOpenModeValue)
        if pending["doctor_window_until"] == nil {
            elder.doctorWindowUntil = (row["doctor_window_until"] as? String).flatMap(Self.parseDate)
        }
        // Perfil de simplificación (migración 007)
        if pending["profile"] == nil, let v = row["profile"] as? String { elder.profile = v }
        if pending["profile_version"] == nil, let v = row["profile_version"] as? Int {
            elder.profileVersion = v
        }
        if pending["profile_overrides"] == nil,
           let overrides = row["profile_overrides"] as? [String: Any],
           let tiles = overrides["tiles"] as? [String: Bool] {
            elder.profileTileOverrides = tiles
        }
        if pending["profile_chosen_at"] == nil {
            elder.profileChosenAt = (row["profile_chosen_at"] as? String).flatMap(Self.parseDate)
        }
    }

    // MARK: HTTP

    /// Insert-or-update by id, so rows created offline or edited later always land.
    private func upsert(_ table: String, _ body: [String: Any]) async -> SyncOutcome {
        await send("POST", "\(table)?on_conflict=id", body: body,
                   prefer: "resolution=merge-duplicates,return=minimal")
    }

    /// `mustMatch`: a PATCH that touches no row (RLS, wrong id) counts as a failure, not as "sent".
    private func send(_ method: String, _ path: String, body: [String: Any]?,
                      prefer: String? = nil, mustMatch: Bool = false) async -> SyncOutcome {
        guard isCloudConfigured else { return .local }
        let (data, status, error) = await rawRequest(method, path, body: body,
                                                     prefer: mustMatch ? "return=representation" : prefer)
        if let error { return .failed(error) }
        if status == 401 || status == 403 { return .failed("sin permiso (HTTP \(status)).") }
        guard (200..<300).contains(status) else { return .failed("HTTP \(status).") }
        if mustMatch && Self.rows(data).isEmpty {
            return .failed("la nube no encontró a esta persona (¿reglas de acceso?).")
        }
        return .sent
    }

    private func rawRequest(_ method: String, _ path: String, body: [String: Any]?,
                            prefer: String? = nil) async -> (Data?, Int, String?) {
        guard let url = URL(string: "\(supabaseUrl)/rest/v1/\(path)") else {
            return (nil, 0, "la dirección de la nube no es válida.")
        }
        var req = URLRequest(url: url, timeoutInterval: 15)
        req.httpMethod = method
        req.setValue(supabaseKey, forHTTPHeaderField: "apikey")
        let token = await bearerToken()
        if !token.isEmpty {
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        } else if authEmail.isEmpty && supabaseKey.hasPrefix("eyJ") {
            // Legado pre-004 SOLO sin login configurado: con cuenta, un Bearer vacío
            // (login fallido o red caída) nunca cae a la anon key (auditoría R3).
            req.setValue("Bearer \(supabaseKey)", forHTTPHeaderField: "Authorization")
        }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if let prefer { req.setValue(prefer, forHTTPHeaderField: "Prefer") }
        if let body { req.httpBody = try? JSONSerialization.data(withJSONObject: body) }
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            return (data, (resp as? HTTPURLResponse)?.statusCode ?? 0, nil)
        } catch {
            return (nil, 0, "no hay conexión con la nube (\(error.localizedDescription)).")
        }
    }

    // MARK: Auth (login de la cuenta, migración 004)

    /// Token de sesión de Supabase Auth (espejo de SupabaseAuth en Android): reutiliza el token
    /// guardado mientras le queden > 60 s, lo refresca al caducar y, si el refresh murió, entra
    /// de nuevo con email y contraseña. "" = sin login configurado (modo legado).
    func bearerToken() async -> String {
        let now = Date().timeIntervalSince1970
        let access = Keychain.read("auth_access", migratingFrom: .standard) ?? ""
        let expires = Keychain.readDouble("auth_expires", migratingFrom: .standard) ?? 0
        if !access.isEmpty && expires - 60 > now { return access }
        let refresh = Keychain.read("auth_refresh", migratingFrom: .standard) ?? ""
        if !refresh.isEmpty, let t = await authToken(grant: "refresh_token", refreshToken: refresh) {
            return t
        }
        guard !authEmail.isEmpty, !authPassword.isEmpty else { return "" }
        return await authToken(grant: "password", refreshToken: nil) ?? ""
    }

    private func authToken(grant: String, refreshToken: String?) async -> String? {
        guard let url = URL(string: "\(supabaseUrl)/auth/v1/token?grant_type=\(grant)") else { return nil }
        var req = URLRequest(url: url, timeoutInterval: 15)
        req.httpMethod = "POST"
        req.setValue(supabaseKey, forHTTPHeaderField: "apikey")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        var body: [String: Any] = [:]
        if let refreshToken {
            body["refresh_token"] = refreshToken
        } else {
            body["email"] = authEmail
            body["password"] = authPassword
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        guard let (data, resp) = try? await URLSession.shared.data(for: req),
              let code = (resp as? HTTPURLResponse)?.statusCode, (200..<300).contains(code),
              let o = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let access = o["access_token"] as? String, !access.isEmpty else {
            // Refresh muerto: se tira la sesión y la próxima llamada hace login completo.
            if refreshToken != nil { signOutAuthSession() }
            return nil
        }
        Keychain.write(access, account: "auth_access", clearingDefaults: .standard)
        if let r = o["refresh_token"] as? String, !r.isEmpty {
            Keychain.write(r, account: "auth_refresh", clearingDefaults: .standard)
        }
        let expiresIn = (o["expires_in"] as? Double) ?? 3600
        Keychain.write(String(Date().timeIntervalSince1970 + expiresIn),
                       account: "auth_expires", clearingDefaults: .standard)
        return access
    }

    private func signOutAuthSession() {
        Keychain.delete("auth_access")
        Keychain.delete("auth_refresh")
        Keychain.delete("auth_expires")
    }

    // MARK: RPC y signup (enlace familia ⇄ LazarilloOS, migración 008)

    /// POST a /rest/v1/rpc/<fn> con el token de sesión. Lo usa «Familia y LazarilloOS».
    func rpc(_ fn: String, _ args: [String: Any]) async -> (status: Int, body: Any?, error: String?) {
        guard let url = URL(string: "\(supabaseUrl)/rest/v1/rpc/\(fn)") else {
            return (0, nil, "la dirección de la nube no es válida.")
        }
        var req = URLRequest(url: url, timeoutInterval: 15)
        req.httpMethod = "POST"
        req.setValue(supabaseKey, forHTTPHeaderField: "apikey")
        let token = await bearerToken()
        if !token.isEmpty { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: args)
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            let body = try? JSONSerialization.jsonObject(with: data)
            return (code, body, nil)
        } catch {
            return (0, nil, "no hay conexión con la nube (\(error.localizedDescription)).")
        }
    }

    /// auth.uid() de la sesión actual (claim sub del JWT), o nil en modo legado.
    var authUserId: String? {
        Self.userId(fromJWT: Keychain.read("auth_access", migratingFrom: .standard) ?? "")
    }

    /// Claim sub de un JWT; nil si el token no tiene la forma esperada.
    nonisolated static func userId(fromJWT token: String) -> String? {
        let parts = token.split(separator: ".")
        guard parts.count >= 2 else { return nil }
        var payload = String(parts[1])
            .replacingOccurrences(of: "-", with: "+")
            .replacingOccurrences(of: "_", with: "/")
        while payload.count % 4 != 0 { payload += "=" }
        guard let data = Data(base64Encoded: payload),
              let o = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let sub = o["sub"] as? String, !sub.isEmpty else { return nil }
        return sub
    }

    /// POST a /functions/v1/<name> con la clave anon y el bearer de la sesión.
    func edgeFunction(_ name: String, body: [String: Any])
        async -> (status: Int, body: Any?, error: String?) {
        guard let url = URL(string: "\(supabaseUrl)/functions/v1/\(name)") else {
            return (0, nil, "la dirección de la nube no es válida.")
        }
        var req = URLRequest(url: url, timeoutInterval: 15)
        req.httpMethod = "POST"
        req.setValue(supabaseKey, forHTTPHeaderField: "apikey")
        let token = await bearerToken()
        if !token.isEmpty {
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        } else if authEmail.isEmpty && supabaseKey.hasPrefix("eyJ") {
            req.setValue("Bearer \(supabaseKey)", forHTTPHeaderField: "Authorization")
        }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            let parsed = try? JSONSerialization.jsonObject(with: data)
            return (code, parsed, nil)
        } catch {
            return (0, nil, "no hay conexión con la nube (\(error.localizedDescription)).")
        }
    }

    /// «Me encargo» (resolve=false) o «Resolver» (resolve=true) de un aviso.
    func acknowledgeAlert(_ alert: AlertMessage, resolve: Bool) async {
        guard alert.messageId > 0 else {
            showToast("Ese aviso no se puede marcar: la nube no le dio número.", kind: .info)
            return
        }
        guard isCloudConfigured else {
            showToast("Conecta la nube para avisar a la familia.", kind: .warning)
            return
        }
        guard alertsBeingAcknowledged.insert(alert.messageId).inserted
        else { return }
        defer { alertsBeingAcknowledged.remove(alert.messageId) }
        let r = await rpc("lazarillo_ack_alert", [
            "p_message_id": alert.messageId, "p_resolve": resolve
        ])
        if let error = r.error {
            showToast(error, kind: .warning)
            return
        }
        guard (200..<300).contains(r.status) else {
            showToast(FamilyLinkText.describeError(status: r.status, body: r.body), kind: .warning)
            return
        }
        showToast(resolve ? "Aviso resuelto." : "Te has encargado del aviso.")
        await refresh()
    }

    /// Confirmación con significado (migración 022): «voy»/«llamo»
    /// detienen el escalado, «no_puedo» lo acelera. Mismo patrón que
    /// acknowledgeAlert; espejo de Android.
    func confirmAlert(_ alert: AlertMessage, kind: String) async {
        guard alert.messageId > 0 else {
            showToast("Ese aviso no se puede confirmar: la nube no le dio número.",
                      kind: .info)
            return
        }
        guard AlertConfirm.isValid(kind) else { return }
        guard isCloudConfigured else {
            showToast("Conecta la nube para avisar a la familia.",
                      kind: .warning)
            return
        }
        guard alertsBeingAcknowledged.insert(alert.messageId).inserted
        else { return }
        defer { alertsBeingAcknowledged.remove(alert.messageId) }
        let r = await rpc("lazarillo_confirm_alert",
                          AlertConfirm.args(messageId: alert.messageId,
                                            kind: kind))
        if let error = r.error {
            showToast(error, kind: .warning)
            return
        }
        guard (200..<300).contains(r.status) else {
            showToast(FamilyLinkText.describeError(status: r.status,
                                                   body: r.body),
                      kind: .warning)
            return
        }
        showToast(AlertConfirm.toast(kind: kind))
        await refresh()
    }

    // MARK: Token push APNs (028, tras flag apagado)

    /// Con el flag apagado (defecto) no pide permiso ni se registra en
    /// APNs: iOS sigue sin notificar hasta que haya cuenta/entitlement.
    /// Encendido, pide permiso y registra; el token llega al AppDelegate
    /// y vuelve por registerPushToken(hexToken:).
    func maybeRegisterPushToken() {
        guard PushTokenCore.registrationEnabled, isCloudConfigured,
              !authEmail.isEmpty, !authPassword.isEmpty else { return }
        Task {
            let center = UNUserNotificationCenter.current()
            let granted = (try? await center.requestAuthorization(
                options: [.alert, .sound, .badge])) ?? false
            guard granted else { return }
            await MainActor.run {
                UIApplication.shared.registerForRemoteNotifications()
            }
        }
    }

    /// Sube el token APNs una vez por token y nube (hash en UserDefaults,
    /// nunca el token). Si la RPC falla se reintenta al siguiente arranque.
    func registerPushToken(hexToken: String) async {
        let lastHash = UserDefaults.standard.string(forKey: "push_token_hash")
        guard PushTokenCore.shouldRegister(
            enabled: PushTokenCore.registrationEnabled,
            cloudConfigured: isCloudConfigured,
            hasSession: !authEmail.isEmpty && !authPassword.isEmpty,
            token: hexToken, lastRegisteredHash: lastHash) else { return }
        let r = await rpc("lazarillo_register_push_token",
                          PushTokenCore.registerArgs(token: hexToken))
        if r.error == nil, (200..<300).contains(r.status) {
            UserDefaults.standard.set(
                PushTokenCore.tokenHash(hexToken.lowercased()),
                forKey: "push_token_hash")
        }
    }

    /// Llama a rpc/lazarillo_export_my_data y devuelve el jsonb legible para compartir/guardar.
    func exportMyData() async -> (text: String?, error: String?) {
        guard isCloudConfigured else {
            return (nil, "conecta la nube para exportar tus datos.")
        }
        let r = await rpc("lazarillo_export_my_data", [:])
        if let error = r.error { return (nil, error) }
        guard (200..<300).contains(r.status) else {
            return (nil, FamilyLinkText.describeError(status: r.status, body: r.body))
        }
        guard let body = r.body, !(body is NSNull) else {
            return (nil, "la nube no devolvió tus datos.")
        }
        let data = (try? JSONSerialization.data(withJSONObject: body,
                                                options: [.prettyPrinted, .sortedKeys])) ?? Data()
        let text = String(data: data, encoding: .utf8) ?? "\(body)"
        return text.isEmpty ? (nil, "la nube no devolvió tus datos.") : (text, nil)
    }

    /// Borra datos/membresía con la RPC y, si existe, la cuenta Auth con account-delete.
    /// La copia local solo se limpia cuando el servidor confirma el borrado de datos.
    func deleteMyData() async -> DataDeletionOutcome {
        guard isCloudConfigured else {
            return .failed("conecta la nube para borrar tus datos.")
        }
        let r = await rpc("lazarillo_delete_my_data", [:])
        if let error = r.error { return .failed(error) }
        guard (200..<300).contains(r.status) else {
            return .failed(FamilyLinkText.describeError(status: r.status, body: r.body))
        }
        clearLocalUserData()
        let a = await edgeFunction("account-delete", body: [:])
        if let error = a.error { return .partiallyDeleted(authError: error) }
        if (200..<300).contains(a.status) {
            return .deleted(accountDeleted: true, accountUnavailable: false)
        }
        if a.status == 404 || a.status == 405 || a.status == 501 {
            return .deleted(accountDeleted: false, accountUnavailable: true)
        }
        return .partiallyDeleted(
            authError: FamilyLinkText.describeError(status: a.status, body: a.body))
    }

    /// Tras confirmar el servidor: fuera datos y fotos locales; queda la familia de ejemplo.
    /// No toca Keychain, UserDefaults ni la configuración de la nube.
    private func clearLocalUserData() {
        for (_, task) in elderPushTasks { task.cancel() }
        elderPushTasks = [:]
        pendingElderFields = [:]
        inFlightElderFields = [:]
        clearAgendaQueue()
        clearExpiredNotices()
        pendingDeletes = []
        imageCache = [:]
        alerts = []
        for name in (try? FileManager.default.contentsOfDirectory(atPath: Self.dataDirectory.path)) ?? [] {
            try? FileManager.default.removeItem(at: Self.fileURL(name))
        }
        elders = Seed.elders
        contacts = Seed.contacts
        reminders = Seed.reminders
        geofences = Seed.geofences
        selectedElderId = "manolo"
        let today = Self.todayString()
        for i in elders.indices { elders[i].morningCheckinDate = today }
        saveSnapshotNow()
    }

    /// Código de vinculación del móvil de un mayor (migración 010, solo admin).
    func deviceInvite(elderId: String) async -> (invite: DeviceInvite?, error: String?) {
        let r = await rpc("lazarillo_device_invite", ["p_elder_id": elderId])
        if let error = r.error { return (nil, error) }
        guard (200..<300).contains(r.status) else {
            return (nil, FamilyLinkText.describeError(status: r.status, body: r.body))
        }
        guard let invite = FamilyLinkText.deviceInvite(from: r.body) else {
            return (nil, "La nube no devolvió un código válido.")
        }
        return (invite, nil)
    }

    /// Alta de cuenta (Supabase Auth signup) desde «Familia y LazarilloOS».
    func signUp(email: String, password: String) async -> (status: Int, body: [String: Any]?, error: String?) {
        guard let url = URL(string: "\(supabaseUrl)/auth/v1/signup") else {
            return (0, nil, "la dirección de la nube no es válida.")
        }
        var req = URLRequest(url: url, timeoutInterval: 15)
        req.httpMethod = "POST"
        req.setValue(supabaseKey, forHTTPHeaderField: "apikey")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: ["email": email, "password": password])
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            let body = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
            return (code, body, nil)
        } catch {
            return (0, nil, "no hay conexión con la nube (\(error.localizedDescription)).")
        }
    }

    private static func rows(_ data: Data?) -> [[String: Any]] {
        guard let data, let arr = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { return [] }
        return arr
    }

    // MARK: Persistence

    nonisolated static func todayString() -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f.string(from: Date())
    }

    private static let iso: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f
    }()

    private static func parseDate(_ s: String) -> Date? {
        let frac = ISO8601DateFormatter()
        frac.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return frac.date(from: s) ?? iso.date(from: s)
    }

    static var dataDirectory: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let dir = base.appendingPathComponent("LazarilloOSFamilia", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    static func fileURL(_ name: String) -> URL { dataDirectory.appendingPathComponent(name) }

    private static func loadSnapshot() -> Snapshot? {
        guard let data = try? Data(contentsOf: fileURL("family.json")),
              let snap = try? JSONDecoder().decode(Snapshot.self, from: data),
              snap.version == snapshotVersion else { return nil }
        return snap
    }

    private func scheduleSave() {
        saveTask?.cancel()
        saveTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 400_000_000)
            guard !Task.isCancelled, let self else { return }
            self.saveSnapshotNow()
        }
    }

    private func saveSnapshotNow() {
        let snap = Snapshot(version: Self.snapshotVersion, selectedElderId: selectedElderId,
                            elders: elders, contacts: contacts,
                            reminders: reminders, geofences: geofences,
                            pendingDeletes: Array(pendingDeletes),
                            pendingElderFieldsJson:
                                Self.encodePendingElderFields(
                                    unsentElderFields()))
        if let data = try? JSONEncoder().encode(snap) {
            try? data.write(to: Self.fileURL("family.json"), options: .atomic)
        }
    }

    /// Puts the sample family back (keeps the cloud connection).
    func resetToSample() {
        clearExpiredNotices()
        clearAgendaQueue()
        for (_, task) in elderPushTasks { task.cancel() }
        elderPushTasks = [:]
        inFlightElderFields = [:]
        for name in (try? FileManager.default.contentsOfDirectory(atPath: Self.dataDirectory.path)) ?? [] {
            try? FileManager.default.removeItem(at: Self.fileURL(name))
        }
        imageCache = [:]
        pendingElderFields = [:]
        pendingDeletes = []
        elders = Seed.elders
        contacts = Seed.contacts
        reminders = Seed.reminders
        geofences = Seed.geofences
        selectedElderId = "manolo"
        let today = Self.todayString()
        for i in elders.indices { elders[i].morningCheckinDate = today }
        showToast("Datos de ejemplo restaurados", kind: .info)
    }
}

extension UIImage {
    func resizedToFit(maxSide: CGFloat) -> UIImage {
        let longest = max(size.width, size.height)
        guard longest > maxSide else { return self }
        let scale = maxSide / longest
        let target = CGSize(width: size.width * scale, height: size.height * scale)
        return UIGraphicsImageRenderer(size: target).image { _ in draw(in: CGRect(origin: .zero, size: target)) }
    }
}

// MARK: - Sample family (shown until the cloud sends real data)

enum Seed {
    static let elders: [ElderProfile] = [
        ElderProfile(
            id: "carmen", name: "Carmen", age: 78, phone: "", deviceName: "",
            secretFamilyWord: "",
            showRadioTile: true, showBankTile: false, showWhatsappTile: true,
            autoSpeakerphone: true, blockUnknownCallers: true, doctorWindowUntil: nil,
            batteryPercent: 88, isCharging: false, inQuietMode: false, morningCheckinDate: "",
            locationName: "En casa", latitude: 40.4153, longitude: -3.7074,
            telemetryUpdatedAt: nil, telemetryIsSample: true
        ),
        ElderProfile(
            id: "paco", name: "Paco", age: 81, phone: "", deviceName: "",
            secretFamilyWord: "",
            showRadioTile: true, showBankTile: false, showWhatsappTile: true,
            autoSpeakerphone: true, blockUnknownCallers: true, doctorWindowUntil: nil,
            batteryPercent: 94, isCharging: true, inQuietMode: false, morningCheckinDate: "",
            locationName: "En casa", latitude: 40.4166, longitude: -3.7029,
            telemetryUpdatedAt: nil, telemetryIsSample: true
        ),
        ElderProfile(
            id: "manolo", name: "Manolo", age: 83, phone: "", deviceName: "Móvil de ejemplo",
            secretFamilyWord: "",
            showRadioTile: true, showBankTile: false, showWhatsappTile: true,
            autoSpeakerphone: true, blockUnknownCallers: true, doctorWindowUntil: nil,
            batteryPercent: 100, isCharging: true, inQuietMode: false, morningCheckinDate: "",
            locationName: "En casa", latitude: 40.4161, longitude: -3.7046,
            telemetryUpdatedAt: nil, telemetryIsSample: true
        ),
        ElderProfile(
            id: "pilar", name: "Pilar", age: 80, phone: "", deviceName: "",
            secretFamilyWord: "",
            showRadioTile: true, showBankTile: false, showWhatsappTile: true,
            autoSpeakerphone: true, blockUnknownCallers: true, doctorWindowUntil: nil,
            batteryPercent: 79, isCharging: false, inQuietMode: true, morningCheckinDate: "",
            locationName: "En la parroquia (modo misa)", latitude: 40.4180, longitude: -3.7061,
            telemetryUpdatedAt: nil, telemetryIsSample: true
        )
    ]

    static let contacts: [ElderContact] = [
        ElderContact(elderId: "manolo", name: "Hijos", relation: "Hijos", phone: "+34 600 000 001", isSpeedDial: true, autoAnswer: true, sortOrder: 0, isSample: true),
        ElderContact(elderId: "manolo", name: "Nietos", relation: "Nietos", phone: "+34 600 000 002", isSpeedDial: true, autoAnswer: false, sortOrder: 1, isSample: true),
        ElderContact(elderId: "manolo", name: "Casa", relation: "Fijo de casa", phone: "+34 910 000 003", isSpeedDial: true, autoAnswer: false, sortOrder: 2, isSample: true)
    ]

    static let reminders: [ElderReminder] = [
        ElderReminder(elderId: "manolo", timeHm: "08:00", title: "Pastilla del colesterol", isFastingAlert: false, hasVoiceNote: false, hasBoxPhoto: false, isSample: true),
        ElderReminder(elderId: "manolo", timeHm: "20:00", title: "Pastilla de la tensión", isFastingAlert: false, hasVoiceNote: false, hasBoxPhoto: false, isSample: true),
        ElderReminder(elderId: "carmen", timeHm: "09:30", title: "Revisión en el centro de salud", isFastingAlert: true, hasVoiceNote: false, hasBoxPhoto: false, isSample: true)
    ]

    static let geofences: [QuietGeofence] = [
        QuietGeofence(elderId: "manolo", name: "Parroquia del barrio", kind: "church", latitude: 40.4180, longitude: -3.7061, radiusMeters: 90, isSample: true),
        QuietGeofence(elderId: "manolo", name: "Centro de salud", kind: "clinic", latitude: 40.4137, longitude: -3.7008, radiusMeters: 110, isSample: true)
    ]
}
