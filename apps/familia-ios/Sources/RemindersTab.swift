import SwiftUI
import PhotosUI
import AVFoundation

struct RemindersTab: View {
    @EnvironmentObject var store: FamilyStore
    @State private var editing: ElderReminder?

    var body: some View {
        if store.elders.isEmpty {
            EmptyFamilyView()
        } else {
        let elder = store.currentElder
        let live = store.isLive(elder)
        let list = store.medications(for: elder.id)
        let taken = list.filter { $0.status == .taken }.count

        List {
            if !list.isEmpty {
                Section {
                    HStack(spacing: 14) {
                        if live {
                            Gauge(value: Double(taken), in: 0...Double(max(list.count, 1))) {
                                EmptyView()
                            } currentValueLabel: {
                                Text("\(taken)/\(list.count)").font(.caption.bold())
                            }
                            .gaugeStyle(.accessoryCircularCapacity)
                            .tint(Brand.callGreen)
                        } else {
                            Image(systemName: "pills.fill")
                                .font(.title2)
                                .foregroundStyle(.white)
                                .frame(width: 52, height: 52)
                                .background(Brand.callGreen.gradient, in: Circle())
                        }
                        VStack(alignment: .leading, spacing: 2) {
                            Text(list.count == 1 ? "1 aviso al día" : "\(list.count) avisos al día").font(.headline)
                            Text(live
                                 ? "\(taken) de \(list.count) tomas confirmadas en su móvil"
                                 : "Cuando su móvil esté conectado verás aquí si las confirma")
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                        }
                    }
                    .padding(.vertical, 4)
                }
            }

            Section {
                if list.isEmpty {
                    ContentUnavailableView {
                        Label("Sin avisos", systemImage: "pills")
                    } description: {
                        Text("Su móvil le avisará a pantalla completa y en voz alta a la hora de cada medicina.")
                    }
                }
                ForEach(list) { r in
                    Button { editing = r } label: {
                        ReminderRow(reminder: r, live: live && !r.isSample,
                                    also: MedTimes.alsoAtCaption(
                                        MedTimes.otherTimes(
                                            rows: list.map {
                                                MedTimes.Row(id: $0.id, title: $0.title,
                                                             timeHm: $0.timeHm)
                                            },
                                            row: MedTimes.Row(id: r.id, title: r.title,
                                                              timeHm: r.timeHm))),
                                    boxImage: r.hasBoxPhoto ? store.image(for: "box-\(r.id)") : nil,
                                    voiceURL: store.voiceURL(for: r))
                    }
                    .buttonStyle(.plain)
                }
                .onDelete { offsets in
                    store.deleteReminders(offsets.map { list[$0].id })
                }
            } header: {
                if !list.isEmpty { Text("Avisos de \(elder.name)") }
            } footer: {
                if !list.isEmpty { Text("Toca un aviso para cambiarlo. Desliza a la izquierda para quitarlo.") }
            }

            MedEscalationSection(elder: elder, live: live)

            AlarmsSection(elder: elder, live: live, editing: $editing)
        }
        .safeAreaInset(edge: .bottom) {
            AddButton(title: "Añadir medicina") {
                editing = ElderReminder(elderId: elder.id, timeHm: "09:00", title: "",
                                        isFastingAlert: false, hasVoiceNote: false, hasBoxPhoto: false)
            }
        }
        .sheet(item: $editing) { r in
            if r.isAlarm {
                AlarmEditor(reminder: r, isNew: !store.reminders.contains(where: { $0.id == r.id }))
            } else {
                ReminderEditor(reminder: r, isNew: !store.reminders.contains(where: { $0.id == r.id }))
            }
        }
        }
    }
}

struct ReminderRow: View {
    let reminder: ElderReminder
    let live: Bool
    /// "También a las 14:00 y 21:00" cuando la misma medicina suena a
    /// otras horas, o "" cuando no.
    var also: String = ""
    let boxImage: UIImage?
    let voiceURL: URL?
    @StateObject private var player = VoicePlayer()

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Text(reminder.timeHm)
                .font(.title3.weight(.bold).monospacedDigit())
                .frame(width: 62, alignment: .leading)

            VStack(alignment: .leading, spacing: 6) {
                Text(reminder.title).font(.body.weight(.semibold))
                if !also.isEmpty {
                    Text(also)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                HStack(spacing: 6) {
                    if reminder.isFastingAlert {
                        Pill(text: "En ayunas", systemImage: "fork.knife", tint: .orange)
                    }
                    if let voiceURL {
                        Button {
                            player.toggle(voiceURL)
                        } label: {
                            Pill(text: player.isPlaying ? "Parar" : "Tu voz",
                                 systemImage: player.isPlaying ? "stop.fill" : "play.fill",
                                 tint: Brand.photosBlue)
                        }
                        .buttonStyle(.plain)
                    }
                    if live { statusPill }
                }
            }

            Spacer(minLength: 0)

            if let boxImage {
                Image(uiImage: boxImage)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 48, height: 48)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                    .accessibilityLabel("Foto de la caja")
            }
        }
        .padding(.vertical, 4)
    }

    /// Estado de hoy de esta toma, con su propia ventana de escalado
    /// (MedConfirmPolicy): dentro de la ventana aún solo está
    /// pendiente; pasada la ventana sin confirmar es el estado por el
    /// que se avisa a la familia. Un aviso en ayunas no es una toma y
    /// no lleva píldora de confirmación.
    private var doseState: MedConfirmPolicy.State {
        let startOfDay = Calendar.current.startOfDay(for: Date())
        let scheduledMin = Int64(startOfDay.timeIntervalSince1970 / 60)
            + Int64(MedTimes.minutesOf(reminder.timeHm))
        let nowMin = Int64(Date().timeIntervalSince1970 / 60)
        return MedConfirmPolicy.state(
            scheduledMin: scheduledMin, nowMin: nowMin,
            confirmed: reminder.confirmedDate == FamilyStore.todayString(),
            fasting: reminder.isFastingAlert,
            windowMin: reminder.medWindowMinValue)
    }

    @ViewBuilder private var statusPill: some View {
        switch doseState {
        case .confirmed:
            Pill(text: "Tomada", systemImage: "checkmark", tint: Brand.callGreen)
        case .escalate:
            Pill(text: "Sin confirmar", systemImage: "exclamationmark",
                 tint: Brand.danger)
        case .due:
            Pill(text: "Pendiente de confirmar", systemImage: "clock", tint: .orange)
        case .upcoming:
            Pill(text: "Pendiente", systemImage: "clock", tint: .secondary)
        case .fasting:
            EmptyView()
        }
    }
}

/// Interruptor del escalado de medicinas sin confirmar: apagado por
/// defecto, solo se ofrece con la migración 027 en la nube (sin la
/// columna, enviarlo haría fallar el resto de ajustes). Encenderlo es
/// decisión de la familia: a los 30 min su móvil le reavisa y al pasar
/// la ventana de cada toma (30/60/120, se elige en cada medicina) la
/// familia recibe el aviso en Avisos.
struct MedEscalationSection: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile
    let live: Bool

    var body: some View {
        if live && store.cloudHasElderColumn("med_escalation_enabled") {
            Section {
                Toggle(isOn: Binding(
                    get: { elder.medEscalationEnabledValue },
                    set: { store.setMedEscalationEnabled($0, elderId: elder.id) })) {
                    VStack(alignment: .leading, spacing: 2) {
                        Label("Avisar a la familia si no confirma",
                              systemImage: "exclamationmark.triangle")
                        Text(elder.medEscalationEnabledValue
                             ? "Su móvil le reavisa a los 30 minutos y, si sigue "
                                 + "sin confirmar, os llega un aviso a Avisos."
                             : "Apagado: nadie recibe aviso si una toma queda "
                                 + "sin confirmar.")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                }
            } header: {
                Text("Si no confirma una medicina")
            } footer: {
                Text("La espera de cada medicina (30, 60 o 120 minutos) se elige "
                     + "tocando la medicina. Confirmar tarde cierra el aviso. "
                     + "Nunca llama al 112 ni a teleasistencia.")
            }
        }
    }
}

struct ReminderEditor: View {
    @EnvironmentObject var store: FamilyStore
    @Environment(\.dismiss) private var dismiss
    let reminder: ElderReminder
    let isNew: Bool

    @State private var time: Date
    @State private var title: String
    @State private var fasting: Bool
    @State private var windowMin: Int
    /// «¿A qué horas?» de una medicina nueva: las comidas de
    /// MedTimes.meals (toca para elegir, la hora se cambia en la fila)
    /// y hasta MedTimes.maxTimes en total con «Añadir otra hora». Solo
    /// estado de pantalla; una fila que ya existe conserva su única
    /// hora y crece con «Copiar a otra hora».
    @State private var choices: [Choice]
    @State private var confirmDelete = false
    @State private var copyDate: Date?
    @State private var alertTitle = ""
    @State private var alertText: String?
    @State private var dismissAfterAlert = false

    struct Choice: Identifiable {
        let id = UUID()
        let label: String
        var timeHm: String
        var selected: Bool
        let extra: Bool
    }

    init(reminder: ElderReminder, isNew: Bool) {
        self.reminder = reminder
        self.isNew = isNew
        _time = State(initialValue: Self.date(for: reminder.timeHm))
        _title = State(initialValue: reminder.title)
        _fasting = State(initialValue: reminder.isFastingAlert)
        _windowMin = State(initialValue: reminder.medWindowMinValue)
        // La primera comida (Desayuno) empieza elegida, como la única
        // hora 09:00 de antes.
        _choices = State(initialValue: MedTimes.meals.enumerated().map { index, meal in
            Choice(label: meal.label, timeHm: meal.timeHm,
                   selected: index == 0, extra: false)
        })
    }
    @State private var boxItem: PhotosPickerItem?
    @State private var boxImage: UIImage?
    @StateObject private var recorder = VoiceRecorder()

    private let suggestions = ["Pastilla de la tensión", "Pastilla del azúcar", "Sintrom", "Gotas de los ojos", "Análisis de sangre"]

    private static func date(for hm: String) -> Date {
        let t = MedTimes.parse(hm)
        return Calendar.current.date(bySettingHour: t.h, minute: t.m,
                                     second: 0, of: Date()) ?? Date()
    }

    /// Las horas elegidas, tal como las dejó la familia (con repetidas
    /// si las hay: saveProblem se lo dice).
    private var chosenTimes: [String] {
        choices.filter(\.selected).map(\.timeHm)
    }

    /// Solo medicinas: un despertador con el mismo título no es una
    /// toma de esta medicina.
    private var medRows: [MedTimes.Row] {
        store.medications(for: reminder.elderId).map {
            MedTimes.Row(id: $0.id, title: $0.title, timeHm: $0.timeHm)
        }
    }

    private var cleanTitle: String {
        title.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationStack {
            Form {
                if isNew {
                    Section {
                        ForEach($choices) { $choice in
                            choiceRow($choice)
                        }
                        Button {
                            addExtra()
                        } label: {
                            Label("Añadir otra hora", systemImage: "plus")
                        }
                        .disabled(!MedTimes.canAddTime(count: chosenTimes.count,
                                                       fasting: fasting))
                    } header: {
                        Text("¿A qué horas?")
                    } footer: {
                        Text(timesFooter)
                    }
                } else {
                    Section {
                        DatePicker("Hora", selection: $time, displayedComponents: .hourAndMinute)
                            .datePickerStyle(.wheel)
                            .labelsHidden()
                            .frame(maxWidth: .infinity)
                    }
                }

                Section {
                    TextField("¿Qué tiene que tomar?", text: $title, axis: .vertical)
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack {
                            ForEach(suggestions, id: \.self) { s in
                                Button(s) { title = s }
                                    .buttonStyle(.bordered)
                                    .font(.footnote)
                            }
                        }
                    }
                } footer: {
                    Text("Escríbelo como se lo dirías tú: «la pastilla pequeña de la mañana». Su móvil se lo leerá en voz alta.")
                }

                Section {
                    Toggle(isOn: $fasting) {
                        Label("Es en ayunas", systemImage: "fork.knife")
                    }
                } footer: {
                    Text(fasting
                         ? "Su móvil le dirá «HOY NO DESAYUNES» todas las mañanas mientras este aviso exista. Quítalo después del análisis."
                         : "Para análisis: su móvil le dirá «No desayunes».")
                }

                // Ventana de escalado de esta toma (30/60/120): solo
                // tiene efecto con el interruptor de escalado encendido
                // en la pestaña Medicinas.
                Section {
                    Picker("Espera", selection: $windowMin) {
                        ForEach(MedConfirmPolicy.windowChoicesMin, id: \.self) { choice in
                            Text("\(choice) min").tag(choice)
                        }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                } header: {
                    Text("Si no la confirma, avisar a la familia en")
                } footer: {
                    Text("Su móvil le reavisa a los 30 minutos. Pasada esta espera "
                         + "sin confirmar, la familia recibe un aviso (si el escalado "
                         + "está encendido en Medicinas). En ayunas nunca se escala.")
                }

                Section {
                    PhotosPicker(selection: $boxItem, matching: .images) {
                        HStack {
                            Label(boxImage == nil ? "Foto de la caja" : "Cambiar foto de la caja", systemImage: "camera.viewfinder")
                            Spacer()
                            if let boxImage {
                                Image(uiImage: boxImage)
                                    .resizable().scaledToFill()
                                    .frame(width: 40, height: 40)
                                    .clipShape(RoundedRectangle(cornerRadius: 8))
                            }
                        }
                    }
                    VoiceRecorderRow(recorder: recorder)
                } header: {
                    Text("Ayudas (opcional)")
                } footer: {
                    Text("La foto y tu voz se guardan en este iPhone. Todavía no se envían a su móvil: allí oirá la voz del móvil.")
                }

                if !isNew {
                    if let copyDate {
                        Section {
                            DatePicker("Hora de la copia",
                                       selection: Binding(
                                           get: { copyDate },
                                           set: { self.copyDate = $0 }),
                                       displayedComponents: .hourAndMinute)
                                .datePickerStyle(.wheel)
                                .labelsHidden()
                                .frame(maxWidth: .infinity)
                            Button("Copiar a las \(Fmt.hourMinute(copyDate))") {
                                confirmCopy()
                            }
                            Button("Cancelar la copia", role: .cancel) {
                                self.copyDate = nil
                            }
                        } header: {
                            Text("Copiar a otra hora")
                        } footer: {
                            Text("Crea otro aviso igual (nombre, foto de la caja y tu "
                                 + "voz) a la hora que elijas, para que suene varias "
                                 + "veces al día. Cada toma se confirma por separado.")
                        }
                    } else {
                        Section {
                            Button {
                                startCopy()
                            } label: {
                                Label("Copiar a otra hora", systemImage: "plus")
                            }
                        } footer: {
                            Text("Crea otro aviso igual (nombre, foto de la caja y tu "
                                 + "voz) a la hora que elijas, para que suene varias "
                                 + "veces al día. Cada toma se confirma por separado.")
                        }
                    }
                }

                if !isNew {
                    Section {
                        Button("Quitar este aviso", role: .destructive) { confirmDelete = true }
                    }
                }
            }
            .navigationTitle(isNew ? "Nueva medicina" : "Cambiar medicina")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancelar") {
                        recorder.discard()
                        dismiss()
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Guardar") { save() }
                        .disabled(cleanTitle.isEmpty)
                }
            }
            .confirmationDialog("¿Quitar el aviso \(MedTimes.ofTimes([reminder.timeHm]))?",
                                isPresented: $confirmDelete, titleVisibility: .visible) {
                Button("Quitar", role: .destructive) {
                    recorder.discard()
                    store.deleteReminders([reminder.id])
                    dismiss()
                }
            }
            .alert("\(alertTitle)", isPresented: Binding(
                get: { alertText != nil },
                set: { if !$0 { alertText = nil } })) {
                Button("Vale") {
                    if dismissAfterAlert { dismiss() }
                }
            } message: {
                Text(alertText ?? "")
            }
            .onChange(of: boxItem) { _, item in
                Task {
                    if let data = try? await item?.loadTransferable(type: Data.self),
                       let img = UIImage(data: data) {
                        boxImage = img
                    }
                }
            }
        }
    }

    // MARK: Horas de una medicina nueva

    private var timesFooter: String {
        let chosen = chosenTimes
        if fasting { return "En ayunas: elige una sola hora, la del análisis." }
        if chosen.isEmpty { return "Elige al menos una hora." }
        let when = "Su móvil le avisará \(MedTimes.atTimes(chosen))."
        if chosen.count == 1 { return when }
        let each = " Se crea un aviso por cada hora y cada toma se confirma por separado."
        return chosen.count >= MedTimes.maxTimes
            ? when + each + " Como mucho \(MedTimes.maxTimes) horas."
            : when + each
    }

    private var limitText: String {
        fasting
            ? "Un aviso en ayunas lleva una sola hora: la del análisis."
            : "Como mucho \(MedTimes.maxTimes) horas por medicina."
    }

    private func choiceRow(_ choice: Binding<Choice>) -> some View {
        let c = choice.wrappedValue
        return HStack(spacing: 12) {
            Button {
                toggle(choice)
            } label: {
                Image(systemName: c.selected ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .foregroundStyle(c.selected ? Brand.callGreen : Color.secondary)
            }
            .buttonStyle(.borderless)
            .accessibilityLabel("\(c.label), \(c.timeHm), "
                                + (c.selected ? "elegida" : "sin elegir"))
            Text(c.label)
            Spacer()
            DatePicker("", selection: Binding(
                get: { Self.date(for: c.timeHm) },
                set: { newDate in
                    var v = choice.wrappedValue
                    v.timeHm = Fmt.hourMinute(newDate)
                    if !v.selected
                        && MedTimes.canAddTime(count: chosenTimes.count,
                                               fasting: fasting) {
                        v.selected = true
                    }
                    choice.wrappedValue = v
                }), displayedComponents: .hourAndMinute)
                .labelsHidden()
                .accessibilityLabel("Cambiar la hora de \(c.label), \(c.timeHm)")
            if c.extra {
                Button(role: .destructive) {
                    choices.removeAll { $0.id == c.id }
                } label: {
                    Image(systemName: "trash")
                }
                .buttonStyle(.borderless)
                .accessibilityLabel("Quitar la hora \(c.timeHm)")
            }
        }
    }

    private func toggle(_ choice: Binding<Choice>) {
        var v = choice.wrappedValue
        if !v.selected
            && !MedTimes.canAddTime(count: chosenTimes.count, fasting: fasting) {
            showAlert(title: "No caben más horas", text: limitText)
            return
        }
        v.selected.toggle()
        choice.wrappedValue = v
    }

    private func addExtra() {
        guard MedTimes.canAddTime(count: chosenTimes.count, fasting: fasting) else {
            showAlert(title: "No caben más horas", text: limitText)
            return
        }
        let t = MedTimes.suggestedExtraTime(taken: chosenTimes)
        if MedTimes.sortedUnique(chosenTimes).contains(t) {
            showAlert(title: "Esa hora ya está",
                      text: "Ya avisa \(MedTimes.atTimes([t])).")
            return
        }
        choices.append(Choice(label: "Otra hora", timeHm: t,
                              selected: true, extra: true))
    }

    // MARK: Guardar y copiar

    private func editedReminder() -> ElderReminder {
        var r = reminder
        r.timeHm = MedTimes.normalize(Fmt.hourMinute(time))
        r.title = cleanTitle
        r.isFastingAlert = fasting
        r.medWindowMinValue = windowMin
        return r
    }

    private func save() {
        recorder.stop()
        guard !cleanTitle.isEmpty else { return }
        if isNew {
            let chosen = chosenTimes
            if let problem = MedTimes.saveProblem(
                rows: medRows, title: cleanTitle, times: chosen,
                fasting: fasting, ignoreId: nil) {
                showAlert(title: "No se puede guardar", text: problem)
                return
            }
            var base = reminder
            base.title = cleanTitle
            base.isFastingAlert = fasting
            base.medWindowMinValue = windowMin
            let fresh = MedTimes.sortedUnique(chosen).map { base.newRow(at: $0) }
            store.addReminders(fresh, boxPhoto: boxImage,
                               voiceFile: recorder.recordedURL)
        } else {
            let r = editedReminder()
            if let problem = MedTimes.editProblem(
                rows: medRows, id: r.id, title: cleanTitle,
                time: r.timeHm, fasting: fasting) {
                showAlert(title: "No se puede guardar", text: problem)
                return
            }
            store.saveReminder(r, boxPhoto: boxImage,
                               voiceFile: recorder.recordedURL)
        }
        dismiss()
    }

    /// «Copiar a otra hora»: primero valida la edición como se
    /// guardaría con la copia y sugiere la siguiente hora que quepa;
    /// la copia confirma y escala por separado de la original
    /// (MedConfirmPolicy).
    private func startCopy() {
        recorder.stop()
        let r = editedReminder()
        var problem = MedTimes.editProblem(
            rows: medRows, id: r.id, title: cleanTitle,
            time: r.timeHm, fasting: fasting)
        if problem == nil && fasting {
            problem = MedTimes.copyProblem(
                rows: medRows, title: cleanTitle, time: r.timeHm, fasting: true)
        }
        if let problem {
            showAlert(title: "No se puede copiar", text: problem)
            return
        }
        let after = MedTimes.withRow(
            rows: medRows,
            row: MedTimes.Row(id: r.id, title: cleanTitle, timeHm: r.timeHm))
        let taken = after.filter { MedTimes.sameMedicine($0.title, cleanTitle) }
            .map(\.timeHm)
        copyDate = Self.date(for: MedTimes.suggestedExtraTime(taken: taken))
    }

    private func confirmCopy() {
        guard let copyDate else { return }
        let r = editedReminder()
        let copyTime = MedTimes.normalize(Fmt.hourMinute(copyDate))
        // Otra vez aquí, sobre la lista tal como está ahora (un
        // refresco pudo cambiarla con la copia abierta): lo que se
        // guarda con la copia son los campos del editor.
        let now = medRows
        var clash = MedTimes.editProblem(
            rows: now, id: r.id, title: cleanTitle,
            time: MedTimes.normalize(r.timeHm), fasting: fasting)
        if clash == nil {
            let withEdit = MedTimes.withRow(
                rows: now,
                row: MedTimes.Row(id: r.id, title: cleanTitle, timeHm: r.timeHm))
            clash = MedTimes.copyProblem(
                rows: withEdit, title: cleanTitle, time: copyTime,
                fasting: fasting)
        }
        if let clash {
            showAlert(title: "No se puede copiar", text: clash)
            return
        }
        let stored = store.reminders.first { $0.id == r.id }
        if stored == nil || boxImage != nil || recorder.recordedURL != nil
            || !sameFields(stored, r) {
            store.saveReminder(r, boxPhoto: boxImage,
                               voiceFile: recorder.recordedURL)
        }
        let source = store.reminders.first { $0.id == r.id } ?? r
        let photo = boxImage
            ?? (source.hasBoxPhoto ? store.image(for: "box-\(source.id)") : nil)
        let voice = recorder.recordedURL ?? store.voiceURL(for: source)
        store.addReminders([source.newRow(at: copyTime)], boxPhoto: photo,
                           voiceFile: voice)
        if photo == nil && source.hasBoxPhoto {
            dismissAfterAlert = true
            showAlert(title: "Copiado sin la foto de la caja",
                      text: "La foto aún no está en este iPhone. Ponla en el aviso "
                          + "\(MedTimes.ofTimes([copyTime])) si quieres.")
        } else {
            dismiss()
        }
    }

    private func sameFields(_ a: ElderReminder?, _ b: ElderReminder) -> Bool {
        guard let a else { return false }
        return a.title == b.title
            && MedTimes.normalize(a.timeHm) == MedTimes.normalize(b.timeHm)
            && a.isFastingAlert == b.isFastingAlert
            && a.medWindowMinValue == b.medWindowMinValue
    }

    private func showAlert(title: String, text: String) {
        alertTitle = title
        alertText = text
    }
}

// MARK: - Wake-up alarms

/// Alarms ring every day at their time, full screen, and wish her good morning. Kept apart
/// from the medicines; the ones she set herself from her phone say so.
struct AlarmsSection: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile
    let live: Bool
    @Binding var editing: ElderReminder?

    var body: some View {
        let alarms = store.alarms(for: elder.id)
        let ready = store.cloudHasElderColumn("allow_elder_alarms")
        Section {
            if alarms.isEmpty {
                Text("Sin despertadores. Suenan todos los días a su hora, a pantalla completa, y le dan los buenos días.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            ForEach(alarms) { r in
                Button { editing = r } label: {
                    AlarmRow(reminder: r, live: live && !r.isSample)
                }
                .buttonStyle(.plain)
            }
            .onDelete { offsets in
                store.deleteReminders(offsets.map { alarms[$0].id })
            }
            Button {
                editing = ElderReminder(elderId: elder.id, timeHm: "08:00", title: "Despertador",
                                        isFastingAlert: false, hasVoiceNote: false, hasBoxPhoto: false,
                                        kind: "alarm", createdBy: "family")
            } label: {
                Label("Añadir despertador", systemImage: "plus")
            }
            .disabled(!ready)
        } header: {
            Text("Despertadores de \(elder.name)")
        } footer: {
            Text(ready
                 ? "Toca un despertador para cambiarlo. Desliza a la izquierda para quitarlo."
                 : "Tu nube aún no tiene despertadores: falta aplicar la migración 018.")
        }
    }
}

struct AlarmRow: View {
    let reminder: ElderReminder
    let live: Bool

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Text(reminder.timeHm)
                .font(.title3.weight(.bold).monospacedDigit())
                .frame(width: 62, alignment: .leading)

            VStack(alignment: .leading, spacing: 6) {
                Text(reminder.title.isEmpty ? "Despertador" : reminder.title).font(.body.weight(.semibold))
                HStack(spacing: 6) {
                    if reminder.isSetByElder {
                        Pill(text: "Puesta por ella", systemImage: "person.fill", tint: .orange)
                    }
                    if live { statusPill }
                }
            }

            Spacer(minLength: 0)
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder private var statusPill: some View {
        if let at = reminder.stoppedTodayAt {
            Pill(text: at.isEmpty ? "Apagada hoy" : "Apagada hoy a las \(at)", systemImage: "checkmark", tint: Brand.callGreen)
        } else if reminder.status == .late {
            Pill(text: "Sin apagar hoy", systemImage: "bell", tint: .secondary)
        }
    }
}

/// Time and delete only: an alarm has no box photo, fasting or text to say.
struct AlarmEditor: View {
    @EnvironmentObject var store: FamilyStore
    @Environment(\.dismiss) private var dismiss
    let reminder: ElderReminder
    let isNew: Bool

    @State private var time: Date
    @State private var confirmDelete = false

    init(reminder: ElderReminder, isNew: Bool) {
        self.reminder = reminder
        self.isNew = isNew
        let parts = reminder.timeHm.split(separator: ":").compactMap { Int($0) }
        let date = Calendar.current.date(bySettingHour: parts.first ?? 8, minute: parts.count > 1 ? parts[1] : 0,
                                         second: 0, of: Date()) ?? Date()
        _time = State(initialValue: date)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    DatePicker("Hora", selection: $time, displayedComponents: .hourAndMinute)
                        .datePickerStyle(.wheel)
                        .labelsHidden()
                        .frame(maxWidth: .infinity)
                } footer: {
                    Text("Suena todos los días a esta hora. Le dice «Buenos días» y la fecha, y deja de sonar cuando pulsa «¡YA ME HE LEVANTADO!» o a los 10 minutos.")
                }

                if reminder.isSetByElder {
                    Section {
                        Label("Puesta por ella desde su móvil", systemImage: "person.fill")
                            .foregroundStyle(.orange)
                    }
                }

                if !isNew {
                    Section {
                        Button("Quitar este despertador", role: .destructive) { confirmDelete = true }
                    }
                }
            }
            .navigationTitle(isNew ? "Nuevo despertador" : "Cambiar despertador")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancelar") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Guardar") {
                        var r = reminder
                        r.timeHm = Fmt.hourMinute(time)
                        r.kind = "alarm"
                        if r.createdBy == nil { r.createdBy = "family" }
                        if r.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { r.title = "Despertador" }
                        store.saveReminder(r, boxPhoto: nil, voiceFile: nil)
                        dismiss()
                    }
                }
            }
            .confirmationDialog("¿Quitar el despertador de las \(reminder.timeHm)?", isPresented: $confirmDelete, titleVisibility: .visible) {
                Button("Quitar", role: .destructive) {
                    store.deleteReminders([reminder.id])
                    dismiss()
                }
            }
        }
    }
}

// MARK: - Voice

struct VoiceRecorderRow: View {
    @ObservedObject var recorder: VoiceRecorder
    @StateObject private var player = VoicePlayer()

    var body: some View {
        HStack {
            Button {
                Task { await recorder.toggle() }
            } label: {
                Label(label, systemImage: recorder.isRecording ? "stop.circle.fill" : "mic.circle.fill")
                    .foregroundStyle(recorder.isRecording ? Brand.danger : Color.accentColor)
            }
            .buttonStyle(.borderless)
            Spacer()
            if recorder.isRecording {
                Text("\(recorder.elapsed) s")
                    .font(.subheadline.monospacedDigit())
                    .foregroundStyle(Brand.danger)
            } else if let url = recorder.recordedURL {
                Button {
                    player.toggle(url)
                } label: {
                    Image(systemName: player.isPlaying ? "stop.fill" : "play.fill")
                }
                .buttonStyle(.bordered)
                .accessibilityLabel(player.isPlaying ? "Parar" : "Escuchar")
            }
        }
        if let problem = recorder.problem {
            Text(problem).font(.footnote).foregroundStyle(Brand.danger)
        }
    }

    private var label: String {
        if recorder.isRecording { return "Grabando… toca para parar" }
        return recorder.recordedURL == nil ? "Grabar el aviso con tu voz" : "Volver a grabar"
    }
}

@MainActor
final class VoiceRecorder: ObservableObject {
    @Published private(set) var isRecording = false
    @Published private(set) var recordedURL: URL?
    @Published private(set) var elapsed = 0
    @Published private(set) var problem: String?

    private var recorder: AVAudioRecorder?
    private var timer: Timer?
    private let maxSeconds = 15
    private let url = FileManager.default.temporaryDirectory.appendingPathComponent("family_voice.m4a")

    func toggle() async {
        if isRecording { stop(); return }
        let allowed = await AVAudioApplication.requestRecordPermission()
        guard allowed else {
            problem = "Sin permiso para el micrófono. Actívalo en Ajustes › \(Brand.familyAppName)."
            return
        }
        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker])
            try session.setActive(true)
            let rec = try AVAudioRecorder(url: url, settings: [
                AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
                AVSampleRateKey: 22050,
                AVNumberOfChannelsKey: 1,
                AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue
            ])
            guard rec.record(forDuration: TimeInterval(maxSeconds)) else {
                problem = "No se pudo empezar a grabar."
                return
            }
            recorder = rec
            problem = nil
            recordedURL = nil
            elapsed = 0
            isRecording = true
            timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
                Task { @MainActor in
                    guard let self else { return }
                    self.elapsed += 1
                    if self.elapsed >= self.maxSeconds || self.recorder?.isRecording == false { self.stop() }
                }
            }
        } catch {
            problem = "No se pudo grabar: \(error.localizedDescription)"
        }
    }

    func stop() {
        guard isRecording else { return }
        recorder?.stop()
        timer?.invalidate()
        timer = nil
        isRecording = false
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        if FileManager.default.fileExists(atPath: url.path), elapsed > 0 {
            recordedURL = url
        }
    }

    func discard() {
        stop()
        recordedURL = nil
        try? FileManager.default.removeItem(at: url)
    }
}

@MainActor
final class VoicePlayer: NSObject, ObservableObject, AVAudioPlayerDelegate {
    @Published private(set) var isPlaying = false
    private var player: AVAudioPlayer?

    func toggle(_ url: URL) {
        if isPlaying {
            player?.stop()
            isPlaying = false
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
            return
        }
        try? AVAudioSession.sharedInstance().setCategory(.playback)
        player = try? AVAudioPlayer(contentsOf: url)
        player?.delegate = self
        isPlaying = player?.play() ?? false
    }

    nonisolated func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor in
            self.isPlaying = false
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        }
    }
}
