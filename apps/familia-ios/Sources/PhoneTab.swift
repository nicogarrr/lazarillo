import SwiftUI

struct PhoneTab: View {
    @EnvironmentObject var store: FamilyStore

    var body: some View {
        if store.elders.isEmpty {
            EmptyFamilyView()
        } else {
        let elder = store.currentElder
        Form {
            Section {
                PhonePreview(elder: elder, speedDial: store.speedDial(for: elder.id))
                    .frame(maxWidth: .infinity)
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 4, trailing: 0))
            } footer: {
                Text("Vista previa de su pantalla de inicio. Cambia los botones de abajo y mira cómo queda.")
                    .frame(maxWidth: .infinity, alignment: .center)
                    .multilineTextAlignment(.center)
            }

            // Perfil de simplificación (diseño v2.5): se elige una vez en el alta;
            // después solo la familia lo cambia desde aquí.
            ProfileSectionView(elder: elder)

            Section {
                Toggle(isOn: Binding(
                    get: { elder.tileVisible("radio") },
                    set: { store.setProfileTileOverride("radio", $0) })) {
                    Label("Radio", systemImage: "radio.fill")
                }
                Toggle(isOn: Binding(
                    get: { elder.tileVisible("bank") },
                    set: { store.setProfileTileOverride("bank", $0) })) {
                    Label("Mi banco", systemImage: "building.columns.fill")
                }
                Toggle(isOn: Binding(
                    get: { elder.tileVisible("whatsapp") },
                    set: { store.setProfileTileOverride("whatsapp", $0) })) {
                    Label("WhatsApp", systemImage: "message.fill")
                }
            } header: {
                Text("Botones de su pantalla")
            } footer: {
                Text("Llamar y Fotos están siempre, y AYUDA sale siempre la última. El perfil decide el resto; estos interruptores lo personalizan sin cambiar de perfil.")
            }

            Section {
                Toggle(isOn: store.binding(\.allowElderAlarmsValue, column: "allow_elder_alarms")) {
                    Label("Puede poner alarmas", systemImage: "alarm.fill")
                }
                Picker(selection: store.binding(\.maxElderAlarmsValue, column: "max_elder_alarms")) {
                    ForEach(1...5, id: \.self) { n in
                        Text("\(n)").tag(n)
                    }
                } label: {
                    Label("Máximo de alarmas que puede poner", systemImage: "number")
                }
            } header: {
                Text("Despertador")
            } footer: {
                Text(store.cloudHasElderColumn("allow_elder_alarms")
                     ? "Con esto encendido, su pantalla de inicio tiene el botón DESPERTADOR para que ponga sus propias alarmas. Si lo apagas, las que ya tiene siguen sonando: las ves y las quitas en Medicinas."
                     : "Tu nube aún no tiene despertadores: falta aplicar la migración 018.")
            }
            .disabled(!store.cloudHasElderColumn("allow_elder_alarms"))

            Section {
                LabeledContent("Su número") {
                    TextField("+34 600 000 000", text: store.binding(\.phone, column: nil))
                        .keyboardType(.phonePad)
                        .multilineTextAlignment(.trailing)
                }
                Toggle(isOn: store.binding(\.autoSpeakerphone, column: "auto_speakerphone")) {
                    Label("Manos libres al contestar", systemImage: "speaker.wave.3.fill")
                }
                Toggle(isOn: store.binding(\.blockUnknownCallers, column: "block_unknown_callers")) {
                    Label("Bloquear números desconocidos", systemImage: "phone.down.fill")
                }
                if elder.blockUnknownCallers {
                    DoctorWindowRow(elder: elder)
                }
            } header: {
                Text("Llamadas")
            } footer: {
                Text("Con el bloqueo puesto, su móvil rechaza sin sonar las llamadas de números que no tiene en sus contactos (ni en los suyos ni en los de esta app) y las de número oculto. «Espera al médico» las deja pasar 3 horas.")
            }

            Section {
                Picker(selection: store.binding(\.returnHomeModeValue, column: "return_home_mode")) {
                    Text("No").tag("off")
                    Text("Al momento").tag("immediate")
                    Text("Tras unos minutos").tag("delayed")
                } label: {
                    Label("Volver al inicio al bloquear", systemImage: "house.fill")
                }
                if elder.returnHomeModeValue == "delayed" {
                    Picker(selection: store.binding(\.returnHomeDelayMinValue, column: "return_home_delay_min")) {
                        ForEach([1, 2, 5, 10, 15, 30, 60], id: \.self) { minutes in
                            Text("\(minutes) min").tag(minutes)
                        }
                    } label: {
                        Label("Minutos con la pantalla apagada", systemImage: "timer")
                    }
                }
                Picker(selection: store.binding(\.whatsappOpenModeValue, column: "whatsapp_open_mode")) {
                    Text("Seguir donde lo dejó").tag("resume")
                    Text("Empezar siempre en la lista de chats").tag("home")
                } label: {
                    Label("Al abrir WhatsApp", systemImage: "message.fill")
                }
            } header: {
                Text("Al bloquear la pantalla")
            } footer: {
                Text(store.cloudHasElderColumn("return_home_mode")
                     ? "Al encender la pantalla verá su pantalla de inicio, no la última aplicación que usó. Nunca pasa durante una llamada, ni de teléfono ni de WhatsApp."
                     : "Tu nube aún no tiene estos ajustes: falta aplicar la migración 017.")
            }
            .disabled(!store.cloudHasElderColumn("return_home_mode"))

            Section {
                TextField("Palabra secreta", text: store.binding(\.secretFamilyWord, column: "secret_family_word"))
                    .textInputAutocapitalization(.characters)
                    .autocorrectionDisabled()
            } header: {
                Text("Contra estafas")
            } footer: {
                Text("Si le llama un número que no está en sus contactos, su móvil le recuerda que pida esta palabra. Quien no la sepa, no es de la familia.")
            }

            Section {
                SyncStatusLine()
            }
        }
        .toggleStyle(SwitchToggleStyle(tint: Brand.callGreen))
        }
    }
}

struct DoctorWindowRow: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile

    var body: some View {
        HStack {
            Label {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Espera al médico")
                    Text(elder.doctorWindowOpen
                         ? "Entran desconocidos hasta las \(Fmt.hourMinute(elder.doctorWindowUntil ?? Date()))"
                         : "Deja pasar desconocidos 3 horas")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            } icon: {
                Image(systemName: "stethoscope")
            }
            Spacer()
            if elder.doctorWindowOpen {
                Button("Cerrar") { store.closeDoctorWindow() }
                    .buttonStyle(.bordered)
            } else {
                Button("Abrir") { store.openDoctorWindow() }
                    .buttonStyle(.borderedProminent)
                    .tint(Brand.photosBlue)
            }
        }
    }
}

struct SyncStatusLine: View {
    @EnvironmentObject var store: FamilyStore

    var body: some View {
        switch (store.isCloudConfigured, store.lastElderSync) {
        case (false, _):
            Label("Guardado en este iPhone. Llegará a su móvil cuando conectes la nube.", systemImage: "icloud.slash")
                .foregroundStyle(.orange)
                .font(.footnote)
        case (true, .some(.sent)):
            Label("Enviado. Su móvil lo aplica en unos \(FamilyStore.phoneSyncMinutes) minutos.", systemImage: "checkmark.icloud")
                .foregroundStyle(Brand.callGreen)
                .font(.footnote)
        case (true, .some(.failed(let why))):
            Label("No se pudo enviar: \(why)", systemImage: "exclamationmark.icloud")
                .foregroundStyle(Brand.danger)
                .font(.footnote)
        default:
            Label("Los cambios se envían solos al dejar de escribir.", systemImage: "icloud")
                .foregroundStyle(.secondary)
                .font(.footnote)
        }
    }
}

// MARK: - Perfil del móvil (diseño v2.5, §3 y §5)

struct ProfileSectionView: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile

    @State private var vision = -1
    @State private var tech = -1
    @State private var lists = -1
    @State private var ageText = ""
    @State private var pendingProfile = ""
    @State private var showFirstConfirm = false
    @State private var showOtherPicker = false
    @State private var showChangePicker = false

    private static let names: [String: String] = [
        "esencial": "Esencial", "medio": "Medio", "avanzado": "Avanzado"]
    private static let keys = ["esencial", "medio", "avanzado"]

    private func description(_ p: String) -> String {
        switch p {
        case "medio":
            return "Teléfono, Fotos, Cámara, Radio, WhatsApp y Mensajes. Dos columnas, letra grande."
        case "avanzado":
            return "Todo lo de Medio más Banco, Mapas y «Más apps» (solo las que permita la familia). Tres columnas."
        default:
            return "Teléfono, Fotos y Radio. Una columna, letra máxima, un solo toque."
        }
    }

    var body: some View {
        if elder.profileChosenAt == nil {
            // Alta: asistente de 4 preguntas + sugerencia + confirmación con consentimiento.
            Section {
                Picker("¿Ve bien la pantalla sin gafas?", selection: $vision) {
                    Text("Sin responder").tag(-1)
                    Text("Sí").tag(0)
                    Text("Con esfuerzo").tag(1)
                    Text("No").tag(2)
                }
                Picker("¿Ha usado WhatsApp o la cámara?", selection: $tech) {
                    Text("Sin responder").tag(-1)
                    Text("Sí").tag(0)
                    Text("Algo").tag(1)
                    Text("Nunca").tag(2)
                }
                Picker("¿Se maneja con listas y deslizar?", selection: $lists) {
                    Text("Sin responder").tag(-1)
                    Text("Sí").tag(0)
                    Text("A veces").tag(1)
                    Text("No").tag(2)
                }
                LabeledContent("Su edad (solo orienta)") {
                    TextField("Edad", text: $ageText)
                        .keyboardType(.numberPad)
                        .multilineTextAlignment(.trailing)
                }
                if vision >= 0, tech >= 0, lists >= 0, let age = Int(ageText), age > 0 {
                    let sug = FamilyStore.suggestProfile(vision: vision, tech: tech, lists: lists, age: age)
                    Text("Sugerimos: \(Self.names[sug] ?? sug)")
                        .font(.headline)
                    Text(description(sug))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Button("Usar \(Self.names[sug] ?? sug)") {
                        pendingProfile = sug
                        showFirstConfirm = true
                    }
                    .buttonStyle(.borderedProminent)
                    Button("Elegir otro perfil") { showOtherPicker = true }
                }
            } header: {
                Text("Perfil de su móvil (se elige una vez)")
            } footer: {
                Text("El perfil solo cambia lo que \(elder.name) ve y toca: el botón AYUDA, los avisos a la familia y la marca de simulado funcionan igual en los tres.")
            }
            .confirmationDialog("Elegir perfil", isPresented: $showOtherPicker, titleVisibility: .visible) {
                ForEach(Self.keys, id: \.self) { key in
                    Button(Self.names[key] ?? key) {
                        pendingProfile = key
                        showFirstConfirm = true
                    }
                }
            }
            .alert("Perfil \(Self.names[pendingProfile] ?? pendingProfile)", isPresented: $showFirstConfirm) {
                Button("Confirmar") { store.chooseProfile(pendingProfile, firstChoice: true) }
                Button("Atrás", role: .cancel) {}
            } message: {
                Text("\(description(pendingProfile))\n\nConfirmas que \(elder.name) (el titular) está de acuerdo: la familia verá su bienestar, su batería y su último contacto, y que eliges este perfil por él. No se volverá a preguntar; después solo lo cambia la familia desde esta app.")
            }
        } else {
            // Ya elegido: estado + cambio con confirmación.
            Section {
                LabeledContent("Perfil actual") {
                    Text(Self.names[elder.effectiveProfile] ?? "Esencial")
                }
                Text(description(elder.effectiveProfile))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Button("Cambiar de perfil") { showChangePicker = true }
            } header: {
                Text("Perfil de su móvil")
            } footer: {
                Text("Solo la familia puede cambiarlo. El cambio llega a su móvil en la próxima sincronización, sin que los botones salten bajo su dedo.")
            }
            .confirmationDialog("Cambiar de perfil", isPresented: $showChangePicker, titleVisibility: .visible) {
                ForEach(Self.keys, id: \.self) { key in
                    if key != elder.effectiveProfile {
                        Button(Self.names[key] ?? key) {
                            store.chooseProfile(key, firstChoice: false)
                        }
                    }
                }
            }
        }
    }
}

// MARK: - Phone preview (mirrors Tile.homeTiles in LazarilloOS)

struct PhonePreview: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile
    let speedDial: [ElderContact]

    private struct TileModel: Identifiable {
        let id: String
        let label: String
        let symbol: String
        /// Same illustration the phone uses (lazarilloos nb_tile_*).
        let art: String
        let color: Color
    }

    /// Same order and rules as lazarilloos Tile.homeTiles() (diseño v2.5):
    /// profile-driven fixed order and AYUDA always last, whatever the profile.
    private var tiles: [TileModel] {
        var list: [TileModel] = []
        if elder.tileVisible("phone") {
            list.append(TileModel(id: "phone", label: "LLAMAR", symbol: "phone.fill", art: "nb_tile_phone", color: Brand.callGreen))
        }
        if elder.tileVisible("photos") {
            list.append(TileModel(id: "photos", label: "FOTOS", symbol: "photo.fill", art: "nb_tile_photos", color: Brand.photosBlue))
        }
        if elder.tileVisible("camera") {
            list.append(TileModel(id: "camera", label: "CÁMARA", symbol: "camera.fill", art: "nb_tile_camera", color: Brand.cameraSlate))
        }
        if elder.tileVisible("radio") {
            list.append(TileModel(id: "radio", label: "RADIO", symbol: "radio.fill", art: "nb_tile_radio", color: Brand.radioWarm))
        }
        if elder.tileVisible("whatsapp") {
            // The phone shows WhatsApp's own installed icon; here a bubble in WhatsApp green.
            list.append(TileModel(id: "whatsapp", label: "WHATSAPP", symbol: "message.fill", art: "", color: Brand.whatsappGreen))
        }
        if elder.tileVisible("messages") {
            list.append(TileModel(id: "messages", label: "MENSAJES", symbol: "message.fill", art: "", color: Color(hex: 0x0F766E)))
        }
        if elder.tileVisible("bank") {
            list.append(TileModel(id: "bank", label: "MI BANCO", symbol: "building.columns.fill", art: "nb_tile_bank", color: Brand.bankNavy))
        }
        if elder.tileVisible("maps") {
            list.append(TileModel(id: "maps", label: "MAPAS", symbol: "map.fill", art: "", color: Color(hex: 0x4D7C0F)))
        }
        if elder.tileVisible("more_apps") {
            list.append(TileModel(id: "more_apps", label: "MÁS APPS", symbol: "square.grid.2x2.fill", art: "", color: Color(hex: 0x64748B)))
        if elder.allowElderAlarmsValue {
            list.append(TileModel(id: "alarm", label: "DESPERTADOR", symbol: "alarm.fill", art: "", color: .orange))
        }
        if list.count % 2 != 0 {
            list.append(TileModel(id: "sos", label: "AYUDA", symbol: "cross.case.fill", art: "nb_tile_sos", color: Brand.danger))
        }
        // AYUDA es siempre la última ficha, en los tres perfiles (regla fija del diseño).
        list.append(TileModel(id: "sos", label: "AYUDA", symbol: "cross.case.fill", art: "nb_tile_sos", color: Brand.danger))
        return list
    }

    var body: some View {
        let width: CGFloat = 236
        VStack(spacing: 0) {
            // Clock band
            TimelineView(.everyMinute) { ctx in
                HStack(alignment: .center, spacing: 8) {
                    Text(Fmt.hourMinute(ctx.date))
                        .font(.system(size: 30, weight: .heavy, design: .rounded))
                        .foregroundStyle(.white)
                    VStack(alignment: .leading, spacing: 0) {
                        Text(Fmt.phoneDate(ctx.date))
                            .foregroundStyle(Color(hex: 0xFDE68A))
                        Text(elder.isCharging ? "Cargando \(elder.batteryPercent) %" : "Batería \(elder.batteryPercent) %")
                            .foregroundStyle(Color(hex: 0x86EFAC))
                    }
                    .font(.system(size: 10, weight: .bold, design: .rounded))
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 12)
                .padding(.top, 22)
                .padding(.bottom, 10)
                .background(Brand.night)
            }

            VStack(spacing: 6) {
                HStack(spacing: 6) {
                    ForEach(0..<3, id: \.self) { i in
                        let c = i < speedDial.count ? speedDial[i] : nil
                        VStack(spacing: 3) {
                            if let c {
                                Avatar(name: c.name, tint: Brand.speedDial[i],
                                       image: store.contactImage(c) ?? LazarilloArt.avatar(for: c.name), size: 26)
                            } else {
                                Circle().fill(Color.secondary.opacity(0.2)).frame(width: 26, height: 26)
                            }
                            Text(c.map { "\(i + 1) · \($0.name)" } ?? "\(i + 1) · —")
                                .font(.system(size: 9, weight: .bold, design: .rounded))
                                .lineLimit(1)
                                .minimumScaleFactor(0.6)
                                .foregroundStyle(.black)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 5)
                        .background(.white, in: RoundedRectangle(cornerRadius: 8))
                        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Brand.speedDial[i], lineWidth: 1.5))
                    }
                }

                let rows = stride(from: 0, to: tiles.count, by: 2).map { Array(tiles[$0..<min($0 + 2, tiles.count)]) }
                VStack(spacing: 6) {
                  ForEach(rows, id: \.first!.id) { row in
                   HStack(spacing: 6) {
                    ForEach(row) { t in
                        VStack(spacing: 4) {
                            Group {
                                if let art = LazarilloArt.image(t.art) {
                                    Image(uiImage: art)
                                        .resizable()
                                        .scaledToFit()
                                } else {
                                    Image(systemName: t.symbol)
                                        .font(.system(size: 26, weight: .semibold))
                                        .foregroundStyle(t.color)
                                }
                            }
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                            Text(t.label)
                                .font(.system(size: 9, weight: .heavy, design: .rounded))
                                .foregroundStyle(.white)
                                .lineLimit(1)
                                .minimumScaleFactor(0.7)
                                .frame(maxWidth: .infinity)
                                .padding(.vertical, 4)
                                .background(t.color, in: Capsule())
                        }
                        .padding(5)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .background(.white, in: RoundedRectangle(cornerRadius: 10))
                        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(t.color, lineWidth: 1.5))
                        .transition(.scale.combined(with: .opacity))
                    }
                   }
                   .frame(maxHeight: 132)
                  }
                }
                .frame(maxHeight: .infinity, alignment: .top)
            }
            .padding(8)
            .frame(maxHeight: .infinity, alignment: .top)
            .background(Color(hex: 0xE2E8F0))
        }
        .frame(width: width, height: width * 1.9)
        .clipShape(RoundedRectangle(cornerRadius: 26, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 26, style: .continuous)
                .strokeBorder(Color.black, lineWidth: 6)
        )
        .shadow(color: .black.opacity(0.2), radius: 14, y: 6)
        .animation(.spring(duration: 0.35), value: tiles.map(\.id))
        .environment(\.colorScheme, .light)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Vista previa: \(tiles.map(\.label).joined(separator: ", "))")
    }
}
