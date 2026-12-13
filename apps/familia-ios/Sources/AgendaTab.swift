import SwiftUI

/*
 * Adaptado del proyecto de origen v0.3.0 (commit 0f4425b) bajo licencia
 * MIT; atribución completa en NOTICE y LICENSES/ en la raíz del repo.
 * Adaptado a LazarilloOs: la agenda
 * vive en la nube con RLS (migración 023, docs/AGENDA.md); sin sesión de
 * familia no hay agenda y nada se inventa en local. Espejo de la pestaña
 * Agenda de familia Android (AgendaScreen).
 */

/// Pestaña «Agenda»: citas, cumpleaños y visitas que la familia apunta para
/// su mayor. Su móvil le avisa la víspera y el mismo día (contrato
/// docs/AGENDA.md §7, en el móvil); aquí se crean, se cambian y se borran
/// (tombstone) y se ve si lo ha confirmado, sin inferirlo nunca.
struct AgendaTab: View {
    @EnvironmentObject var store: FamilyStore
    @State private var editing: AgendaDraft?
    @State private var deleting: AgendaCore.Event?
    @State private var discarding: AgendaQueue.Op?

    var body: some View {
        if store.elders.isEmpty {
            EmptyFamilyView()
        } else {
            agendaList
        }
    }

    private var agendaList: some View {
        let elder = store.currentElder
        let today = FamilyStore.todayString()
        let events = store.agendaEventsFor(elder.id)
        let pending = store.agendaPendingFor(elder.id)
        let notices = store.agendaNoticesFor(elder.id)
        return List {
            Section {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Su agenda").font(.headline)
                    Text("Citas, cumpleaños y visitas. Su móvil le avisa la víspera y el mismo día, "
                         + "en pantalla y en voz alta, y le pide que confirme que lo ha entendido.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                .padding(.vertical, 4)
            }

            if !store.isCloudConfigured {
                Section {
                    Label("Conecta la nube para usar la agenda",
                          systemImage: "icloud.slash")
                        .font(.footnote.weight(.semibold))
                    Text("Las citas viven en la nube de la familia. "
                         + "Lo que ya quedó pendiente en este iPhone "
                         + "se enviará al volver a conectar la misma "
                         + "cuenta; hasta entonces su móvil no lo ve.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            } else if store.agendaStatus == "unavailable" {
                Section {
                    Label("La agenda aún no está en esta nube",
                          systemImage: "exclamationmark.triangle.fill")
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(.orange)
                    Text("Falta aplicar la migración 023 "
                         + "(elder_events). Lo que apuntes quedará "
                         + "pendiente en este iPhone hasta que esté.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }

            // Pendientes y avisos primero: un cambio sin enviar no
            // debe esconderse detrás de la lista de la nube ni
            // parecer guardado (§4).
            if !pending.isEmpty {
                Section {
                    Text("Están guardados en este iPhone y se "
                         + "mandarán al volver la conexión. Hasta "
                         + "entonces su móvil no los ve.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                    ForEach(pending) { op in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(AgendaQueue.kindLabel(op.kind)
                                 + ": «\(op.event.title)» · "
                                 + AgendaCore.whenLabel(
                                    op.event, todayIso: today))
                                .font(.subheadline.weight(.semibold))
                            Text(AgendaQueue.pendingLabel(op))
                                .font(.footnote)
                                .foregroundStyle(.orange)
                            HStack(spacing: 8) {
                                if op.kind != .delete {
                                    Button("Cambiar") {
                                        editing = AgendaDraft(
                                            event: op.event,
                                            isNew: false)
                                    }
                                }
                                Button("Descartar", role: .destructive) {
                                    discarding = op
                                }
                            }
                            .font(.footnote.weight(.semibold))
                            .buttonStyle(.bordered)
                        }
                        .padding(.vertical, 4)
                    }
                    Button("Enviar ahora") {
                        store.flushAgendaQueueSoon()
                    }
                    .font(.footnote.weight(.semibold))
                    .buttonStyle(.bordered)
                } header: {
                    Text(pending.count == 1
                         ? "1 cambio pendiente de enviar"
                         : "\(pending.count) cambios pendientes de enviar")
                }
            }

            if !notices.isEmpty {
                Section {
                    ForEach(notices) { notice in
                        VStack(alignment: .leading, spacing: 6) {
                            Text("«\(notice.title)»: \(notice.message)")
                                .font(.footnote)
                            Button("Entendido") {
                                store.dismissAgendaNotice(notice.noticeId)
                            }
                            .font(.footnote.weight(.semibold))
                            .buttonStyle(.bordered)
                        }
                        .padding(.vertical, 4)
                    }
                } header: {
                    Text("Cambios que no llegaron")
                }
            }

            if store.agendaStatus == "error" {
                Section {
                    Label("No se pudo leer la agenda. Se enseña lo último que se leyó.",
                          systemImage: "exclamationmark.triangle.fill")
                        .font(.footnote)
                        .foregroundStyle(.orange)
                }
            } else if store.isCloudConfigured
                && store.agendaStatus != "loaded"
                && store.agendaStatus != "unavailable" {
                Section {
                    Label("Leyendo su agenda…", systemImage: "clock")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }

            Section {
                if events.isEmpty && pending.isEmpty
                    && store.agendaStatus == "loaded" {
                    ContentUnavailableView {
                        Label("Sin citas apuntadas", systemImage: "calendar.badge.plus")
                    } description: {
                        Text("Apunta la primera: el médico, un cumpleaños, una visita…")
                    }
                }
                ForEach(events) { event in
                    let pendingOp = store.agendaPendingForEvent(event.id)
                    Button {
                        // Cambiar edita lo último apuntado (también
                        // si aún no ha salido). Con el borrado
                        // pendiente no se edita encima.
                        if pendingOp?.kind != .delete {
                            editing = AgendaDraft(
                                event: pendingOp?.event ?? event,
                                isNew: false)
                        }
                    } label: {
                        AgendaRow(event: event, todayIso: today,
                                  ack: ack(for: event, todayIso: today),
                                  refusal: store.agendaRefusalFor(event.id),
                                  pending: pendingOp)
                    }
                    .buttonStyle(.plain)
                    .swipeActions(edge: .trailing) {
                        Button(role: .destructive) {
                            deleting = store.agendaPendingForEvent(
                                event.id)?.event ?? event
                        } label: {
                            Label("Borrar", systemImage: "trash")
                        }
                    }
                }
            } header: {
                if !events.isEmpty { Text("Citas de \(elder.name)") }
            } footer: {
                if !events.isEmpty {
                    Text("Toca una cita para cambiarla. Desliza a la izquierda para borrarla. "
                         + "Solo un admin de la familia puede cambiar la agenda; si tu cuenta es "
                         + "de solo lectura, la nube rechazará el cambio y te lo diremos.")
                }
            }
        }
        .safeAreaInset(edge: .bottom) {
            // También sin red o sin la 023: apuntar encola en este
            // iPhone (§4) y la tarjeta de pendientes lo dice sin
            // fingir guardado. Solo tras una primera lectura, para
            // no apuntar sobre la familia de ejemplo.
            if store.isCloudConfigured && !store.agendaStatus.isEmpty {
                AddButton(title: "Añadir cita") {
                    var draft = AgendaCore.Event()
                    draft.elderId = elder.id
                    draft.dateIso = AgendaCore.WallDate.fromEpochDays(
                        (AgendaCore.parseDate(today)?.epochDays ?? 0) + 1).iso
                    draft.timeHm = "10:00"
                    editing = AgendaDraft(event: draft, isNew: true)
                }
            }
        }
        .sheet(item: $editing) { draft in
            AgendaEditor(draft: draft)
        }
        .confirmationDialog(
            deleting.map { "Borrar «\($0.title)»" } ?? "Borrar cita",
            isPresented: Binding(get: { deleting != nil },
                                 set: { if !$0 { deleting = nil } }),
            titleVisibility: .visible
        ) {
            Button("Borrar", role: .destructive) {
                if let deleting { store.deleteAgendaEvent(deleting) }
                deleting = nil
            }
            Button("Cancelar", role: .cancel) { deleting = nil }
        } message: {
            Text("Dejará de avisarle. La cita borrada se conserva 30 días en la nube "
                 + "para que su móvil vea el borrado.")
        }
        .confirmationDialog(
            "Descartar cambio pendiente",
            isPresented: Binding(get: { discarding != nil },
                                 set: { if !$0 { discarding = nil } }),
            titleVisibility: .visible
        ) {
            Button("Descartar", role: .destructive) {
                if let discarding {
                    store.discardAgendaPending(discarding.opId)
                }
                discarding = nil
            }
            Button("Cancelar", role: .cancel) { discarding = nil }
        } message: {
            Text("«\(discarding?.event.title ?? "")» no se enviará. "
                 + "La nube y su móvil se quedan como están.")
        }
    }

    /// Ack de la próxima vez que toca; la víspera de mañana ya puede tener ack de hoy.
    private func ack(for event: AgendaCore.Event, todayIso: String) -> AgendaCore.Ack? {
        guard let next = AgendaCore.nextOccurrenceIso(event, todayIso: todayIso) else {
            return nil
        }
        return store.agendaAckFor(eventId: event.id, occurrenceDate: next)
            ?? store.agendaAckFor(eventId: event.id, occurrenceDate: todayIso)
    }

}

struct AgendaRow: View {
    let event: AgendaCore.Event
    let todayIso: String
    let ack: AgendaCore.Ack?
    let refusal: AgendaCore.Refusal?
    var pending: AgendaQueue.Op? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(event.title).font(.body.weight(.semibold))
            Text(AgendaCore.whenLabel(event, todayIso: todayIso)
                 + (event.place.isEmpty ? "" : " · \(event.place)"))
                .font(.subheadline)
                .foregroundStyle(.secondary)
            Text(statusText)
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
    }

    private var statusText: String {
        let status = AgendaCore.statusLabel(
            event, ack: ack, refusal: refusal, todayIso: todayIso)
        guard let pending else { return status }
        return AgendaQueue.pendingLabel(pending) + " " + status
    }
}

/// Borrador del editor: la cita tal como se leyó (o vacía) y si es nueva.
struct AgendaDraft: Identifiable {
    let id = UUID()
    var event: AgendaCore.Event
    var isNew: Bool
}

struct AgendaEditor: View {
    @EnvironmentObject var store: FamilyStore
    @Environment(\.dismiss) private var dismiss
    let draft: AgendaDraft

    @State private var title: String
    @State private var place: String
    @State private var date: Date
    @State private var allDay: Bool
    @State private var time: Date
    @State private var repeatKind: String
    @State private var remindDayBefore: Bool
    @State private var remindSameDay: Bool
    @State private var leadMinutes: Int

    init(draft: AgendaDraft) {
        self.draft = draft
        let event = draft.event
        _title = State(initialValue: event.title)
        _place = State(initialValue: event.place)
        _date = State(initialValue: Self.date(fromIso: event.dateIso))
        _allDay = State(initialValue: event.timeHm == nil)
        _time = State(initialValue: Self.time(fromHm: event.timeHm))
        _repeatKind = State(initialValue: event.repeatKind)
        _remindDayBefore = State(initialValue: event.remindDayBefore)
        _remindSameDay = State(initialValue: event.remindSameDay)
        _leadMinutes = State(initialValue: event.leadMinutes)
    }

    private var problem: String? {
        AgendaCore.textProblem(title: title, place: place)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Cita") {
                    TextField("Qué es (p. ej. Médico de cabecera)", text: $title)
                        .textInputAutocapitalization(.sentences)
                    TextField("Dónde (opcional)", text: $place)
                        .textInputAutocapitalization(.sentences)
                }

                Section("Cuándo") {
                    DatePicker("Día", selection: $date, displayedComponents: .date)
                    Toggle("Todo el día", isOn: $allDay)
                    if !allDay {
                        DatePicker("Hora", selection: $time, displayedComponents: .hourAndMinute)
                    }
                    Picker("Se repite", selection: $repeatKind) {
                        ForEach(Array(zip(AgendaCore.repeats, AgendaCore.repeatLabels)),
                                id: \.0) { value, label in
                            Text(label).tag(value)
                        }
                    }
                }

                Section {
                    Toggle("La víspera (20:00)", isOn: $remindDayBefore)
                    Toggle("El mismo día", isOn: $remindSameDay)
                    Picker("El aviso del día, antes de la hora", selection: $leadMinutes) {
                        ForEach(AgendaCore.leadChoices, id: \.self) { lead in
                            Text(lead < 60 ? "\(lead) min" : "\(lead / 60) h").tag(lead)
                        }
                    }
                } header: {
                    Text("Avisos en su móvil")
                } footer: {
                    Text("En pantalla y en voz alta; le pide confirmar que lo ha entendido. "
                         + "Sin enlaces ni números de teléfono: su móvil los rechazaría para que "
                         + "un aviso no pueda ser una estafa. Máximo 40 letras en la cita y en "
                         + "el lugar.")
                }

                if let problem {
                    Section {
                        Label(problem, systemImage: "exclamationmark.triangle.fill")
                            .font(.footnote)
                            .foregroundStyle(Brand.danger)
                    }
                }
            }
            .navigationTitle(draft.isNew ? "Nueva cita" : "Cambiar cita")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancelar") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Guardar") { save() }
                        .disabled(problem != nil)
                }
            }
        }
    }

    private func save() {
        var event = draft.event
        event.title = title.trimmingCharacters(in: .whitespacesAndNewlines)
        event.place = place.trimmingCharacters(in: .whitespacesAndNewlines)
        event.dateIso = Self.iso(from: date)
        event.timeHm = allDay ? nil : Self.hm(from: time)
        event.repeatKind = repeatKind
        event.remindDayBefore = remindDayBefore
        event.remindSameDay = remindSameDay
        event.leadMinutes = leadMinutes
        store.saveAgendaEvent(event, isNew: draft.isNew)
        dismiss()
    }

    // Fecha/hora de pared: se trocea con el calendario local y se guarda
    // como texto ISO/HH:MM, sin convertir zonas (docs/AGENDA.md §3).
    private static func date(fromIso iso: String) -> Date {
        guard let wall = AgendaCore.parseDate(iso) else { return Date() }
        var components = DateComponents()
        components.year = wall.year
        components.month = wall.month
        components.day = wall.day
        components.hour = 12
        return Calendar.current.date(from: components) ?? Date()
    }

    private static func iso(from date: Date) -> String {
        let c = Calendar.current.dateComponents([.year, .month, .day], from: date)
        return AgendaCore.WallDate(year: c.year ?? 1970, month: c.month ?? 1,
                                   day: c.day ?? 1).iso
    }

    private static func time(fromHm hm: String?) -> Date {
        var components = DateComponents()
        components.hour = 10
        components.minute = 0
        if let hm, AgendaCore.isValidTimeHm(hm) {
            components.hour = Int(hm.prefix(2))
            components.minute = Int(hm.suffix(2))
        }
        return Calendar.current.date(from: components) ?? Date()
    }

    private static func hm(from date: Date) -> String {
        let c = Calendar.current.dateComponents([.hour, .minute], from: date)
        return String(format: "%02d:%02d", c.hour ?? 0, c.minute ?? 0)
    }
}
