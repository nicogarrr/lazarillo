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
        let list = store.reminders(for: elder.id)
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
        }
        .safeAreaInset(edge: .bottom) {
            AddButton(title: "Añadir medicina") {
                editing = ElderReminder(elderId: elder.id, timeHm: "09:00", title: "",
                                        isFastingAlert: false, hasVoiceNote: false, hasBoxPhoto: false)
            }
        }
        .sheet(item: $editing) { r in
            ReminderEditor(reminder: r, isNew: !store.reminders.contains(where: { $0.id == r.id }))
        }
        }
    }
}

struct ReminderRow: View {
    let reminder: ElderReminder
    let live: Bool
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

    @ViewBuilder private var statusPill: some View {
        switch reminder.status {
        case .taken: Pill(text: "Tomada", systemImage: "checkmark", tint: Brand.callGreen)
        case .late: Pill(text: "Sin confirmar", systemImage: "exclamationmark", tint: Brand.danger)
        case .upcoming: Pill(text: "Pendiente", systemImage: "clock", tint: .secondary)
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
    @State private var confirmDelete = false

    init(reminder: ElderReminder, isNew: Bool) {
        self.reminder = reminder
        self.isNew = isNew
        let parts = reminder.timeHm.split(separator: ":").compactMap { Int($0) }
        let date = Calendar.current.date(bySettingHour: parts.first ?? 9, minute: parts.count > 1 ? parts[1] : 0,
                                         second: 0, of: Date()) ?? Date()
        _time = State(initialValue: date)
        _title = State(initialValue: reminder.title)
        _fasting = State(initialValue: reminder.isFastingAlert)
    }
    @State private var boxItem: PhotosPickerItem?
    @State private var boxImage: UIImage?
    @StateObject private var recorder = VoiceRecorder()

    private let suggestions = ["Pastilla de la tensión", "Pastilla del azúcar", "Sintrom", "Gotas de los ojos", "Análisis de sangre"]

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    DatePicker("Hora", selection: $time, displayedComponents: .hourAndMinute)
                        .datePickerStyle(.wheel)
                        .labelsHidden()
                        .frame(maxWidth: .infinity)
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
                    Button("Guardar") {
                        recorder.stop()
                        var r = reminder
                        r.timeHm = Fmt.hourMinute(time)
                        r.title = title.trimmingCharacters(in: .whitespacesAndNewlines)
                        r.isFastingAlert = fasting
                        store.saveReminder(r, boxPhoto: boxImage, voiceFile: recorder.recordedURL)
                        dismiss()
                    }
                    .disabled(title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .confirmationDialog("¿Quitar el aviso de las \(reminder.timeHm)?", isPresented: $confirmDelete, titleVisibility: .visible) {
                Button("Quitar", role: .destructive) {
                    recorder.discard()
                    store.deleteReminders([reminder.id])
                    dismiss()
                }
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
