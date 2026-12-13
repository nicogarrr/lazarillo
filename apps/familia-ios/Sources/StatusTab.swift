import SwiftUI
import MapKit

struct StatusTab: View {
    @EnvironmentObject var store: FamilyStore
    @Binding var showCloud: Bool
    @State private var addingPlace = false

    var body: some View {
        if store.elders.isEmpty {
            EmptyFamilyView()
        } else {
        let elder = store.currentElder
        ScrollView {
            VStack(spacing: 16) {
                if !store.hasLiveData {
                    DemoNotice(showCloud: $showCloud)
                }
                StatusHero(elder: elder, live: store.isLive(elder), cloudOK: store.hasLiveData)
                LocationCard(elder: elder, zones: store.geofences(for: elder.id),
                             demo: !store.isCloudConfigured && elder.telemetryIsSample,
                             cloudAnswering: store.hasLiveData)
                CallCard(elder: elder)
                if store.isCloudConfigured {
                    ExpiredNoticesCard(notices: store.expiredNotices.filter {
                        $0.elderId == elder.id && $0.isRecent(at: Date())
                    }, status: store.expiredNoticesStatus)
                }
                if RemoteVolumeCard.enabled && store.isCloudConfigured
                    && store.hasLiveData {
                    VolumeCard(elderId: elder.id)
                        .id("\(elder.id)-\(store.volumeLevelsFor(elder.id).map(RemoteVolumeCard.describe) ?? "sin-fila")-\(store.volumeStatus)")
                }
                QuietPlacesCard(elder: elder, zones: store.geofences(for: elder.id), adding: $addingPlace)
            }
            .padding(16)
            .padding(.bottom, 24)
        }
        .background(Color(.systemGroupedBackground))
        .refreshable { await store.refresh() }
        .sheet(isPresented: $addingPlace) { AddPlaceSheet(elder: elder) }
        }
    }
}

private struct ExpiredNoticesCard: View {
    let notices: [ExpiredNotice]
    let status: String

    var body: some View {
        Card {
            CardHeader(title: "Avisos que ya no ve",
                       subtitle: "Llamadas perdidas y mensajes de los últimos 7 días. No se muestra el texto del mensaje.",
                       systemImage: "bell", tint: .orange)
            switch status {
            case "loaded" where !notices.isEmpty:
                ForEach(notices) { notice in
                    Divider()
                    VStack(alignment: .leading, spacing: 3) {
                        Text(notice.title).font(.subheadline.weight(.semibold))
                        HStack {
                            Text(notice.happenedAt, format: .dateTime.day().month().hour().minute().locale(Locale(identifier: "es_ES")))
                            Text(notice.seen ? "· Lo abrió" : "· No lo abrió")
                        }
                        .font(.footnote).foregroundStyle(.secondary)
                    }
                    .accessibilityElement(children: .combine)
                }
            default:
                Text(statusMessage).font(.footnote).foregroundStyle(.secondary)
            }
        }
    }

    private var statusMessage: String {
        switch status {
        case "loaded": return "Ningún aviso caducado en los últimos 7 días."
        case "unavailable": return "El historial aún no está disponible en esta nube."
        case "error": return "No se pudo cargar. Desliza hacia abajo para actualizar."
        default: return "Esperando la sincronización."
        }
    }
}

/// Volumen mínimo remoto (026, docs/VOLUMEN_REMOTO.md): la tarjeta
/// que pinta RemoteVolumeCard. Solo se muestra con el flag
/// encendido; apagado, nada de esto se ve ni se envía. Guardar
/// escribe elder_volume_settings (RLS admin). Espejo de
/// StatusScreen.volumeCard (Android).
private struct VolumeCard: View {
    @EnvironmentObject var store: FamilyStore
    let elderId: String
    @State private var state: RemoteVolumeCard.State

    init(elderId: String) {
        self.elderId = elderId
        // El borrador arranca de la nube al crear la tarjeta; el
        // .id del padre la recrea si cambia el mayor o lo guardado.
        _state = State(initialValue: .fromCloud(nil))
    }

    var body: some View {
        Card {
            CardHeader(
                title: RemoteVolumeCard.title,
                subtitle: "Lo mínimo que suena su móvil. Puede subirlo siempre; bajar de aquí, no.",
                systemImage: "speaker.wave.2.fill",
                tint: Brand.photosBlue)
            if store.volumeStatus == "unavailable" {
                Text("El volumen mínimo aún no está en esta nube (falta la migración 026).")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            } else {
                ForEach(0..<RemoteVolumeCard.groups, id: \.self) { group in
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(RemoteVolumeCard.groupNames[group])
                                .font(.subheadline.weight(.semibold))
                            Text("mínimo \(state.draft.get(group)) %")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button("−") {
                            state = state.stepped(group: group, delta: -1)
                        }
                        .buttonStyle(.bordered)
                        .disabled(!state.canLower(group: group))
                        .accessibilityLabel(
                            "Bajar \(RemoteVolumeCard.groupNames[group])")
                        Button("+") {
                            state = state.stepped(group: group, delta: 1)
                        }
                        .buttonStyle(.bordered)
                        .disabled(!state.canRaise(group: group))
                        .accessibilityLabel(
                            "Subir \(RemoteVolumeCard.groupNames[group])")
                    }
                }
                Text(state.summary)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Text(RemoteVolumeCard.floorNote)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Button("Guardar volumen mínimo") {
                    store.saveVolumeLevels(elderId: elderId,
                                           levels: state.draft)
                }
                .buttonStyle(.borderedProminent)
                .tint(Brand.photosBlue)
                .disabled(!state.dirty)
                ForEach(store.volumeNoticesFor(elderId), id: \.self) { notice in
                    Text(notice)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .onAppear {
            state = .fromCloud(store.volumeLevelsFor(elderId))
        }
    }
}

struct DemoNotice: View {
    @EnvironmentObject var store: FamilyStore
    @Binding var showCloud: Bool

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: "testtube.2")
                .font(.title2)
                .foregroundStyle(.orange)
            VStack(alignment: .leading, spacing: 6) {
                Text("Modo prueba").font(.headline)
                Text(message)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Button("Conectar la nube") { showCloud = true }
                    .font(.footnote.weight(.semibold))
                    .buttonStyle(.bordered)
                    .tint(.orange)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.orange.opacity(0.1), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
    }

    private var message: String {
        switch store.cloud {
        case .failed(let why):
            return "La nube no responde bien: \(why) Lo que cambies se guarda en este iPhone."
        default:
            return "Batería, ubicación y medicinas son de ejemplo. Lo que cambies se guarda en este iPhone y llegará a los móviles cuando conectes la nube."
        }
    }
}

struct StatusHero: View {
    let elder: ElderProfile
    let live: Bool
    let cloudOK: Bool

    var body: some View {
        Card {
            HStack(spacing: 14) {
                Avatar(name: elder.name, tint: elder.tint, size: 58)
                VStack(alignment: .leading, spacing: 2) {
                    Text(elder.name).font(.title2.bold())
                    Text(subtitle)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }
                Spacer()
            }

            if cloudOK && !live {
                Label("Su móvil todavía no ha enviado datos. Cuando lo haga verás aquí su batería, si se ha levantado y dónde está.", systemImage: "hourglass")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            } else {
            HStack(spacing: 10) {
                StatTile(
                    systemImage: Fmt.batterySymbol(elder.batteryPercent, charging: elder.isCharging),
                    value: "\(elder.batteryPercent) %",
                    caption: elder.isCharging ? "Cargando" : "Batería",
                    tint: Fmt.batteryTint(elder.batteryPercent, charging: elder.isCharging)
                )
                StatTile(
                    systemImage: elder.morningCheckinDone ? "sun.max.fill" : "moon.zzz.fill",
                    value: elder.morningCheckinDone ? "Despierto" : "Aún no",
                    caption: "Hoy",
                    tint: elder.morningCheckinDone ? Brand.callGreen : .orange
                )
                StatTile(
                    systemImage: elder.inQuietMode ? "bell.slash.fill" : "bell.and.waves.left.and.right.fill",
                    value: elder.inQuietMode ? "Vibración" : "Suena",
                    caption: "Timbre",
                    tint: elder.inQuietMode ? Brand.quiet : Brand.photosBlue
                )
            }
            }

            Label(freshness, systemImage: live ? "clock" : "testtube.2")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
    }

    private var subtitle: String {
        elder.deviceName.isEmpty ? "\(elder.age) años" : "\(elder.age) años · \(elder.deviceName)"
    }

    private var freshness: String {
        if !live { return "Datos de ejemplo" }
        guard let at = elder.telemetryUpdatedAt else { return "Recibido de su móvil" }
        return "Actualizado \(Fmt.relative(at))"
    }
}

struct LocationCard: View {
    let elder: ElderProfile
    let zones: [QuietGeofence]
    /// Sample family with no cloud set up: the example pin is fine (and says so).
    let demo: Bool
    /// The cloud answered this session; if not, the map shows the last position received.
    let cloudAnswering: Bool
    @Environment(\.openURL) private var openURL

    var body: some View {
        if elder.hasLiveLocation == true || demo {
            map
        } else {
            // Connected (or connecting) but no recent position from the phone: never show the
            // sample pin, which would look like where they really are.
            Card {
                CardHeader(title: "Ubicación",
                           subtitle: elder.telemetryIsSample
                               ? "Su móvil todavía no ha enviado dónde está. Saldrá aquí en cuanto se conecte y tenga posición."
                               : "Su móvil no ha enviado su posición en la última media hora. Saldrá aquí en cuanto la tenga (unos minutos con wifi o GPS y la ubicación encendida).",
                           systemImage: "location.slash", tint: .secondary)
            }
        }
    }

    private var caption: String {
        guard elder.hasLiveLocation == true else { return "Ubicación de ejemplo" }
        return cloudAnswering ? "Posición que envió su móvil" : "Última posición que envió su móvil"
    }

    private var map: some View {
        let coord = CLLocationCoordinate2D(latitude: elder.latitude, longitude: elder.longitude)
        return Card(padding: 0) {
            Map(initialPosition: .region(MKCoordinateRegion(
                center: coord,
                latitudinalMeters: 900, longitudinalMeters: 900
            )), interactionModes: []) {
                ForEach(zones) { z in
                    MapCircle(center: CLLocationCoordinate2D(latitude: z.latitude, longitude: z.longitude),
                              radius: z.radiusMeters)
                        .foregroundStyle(Brand.quiet.opacity(0.18))
                        .stroke(Brand.quiet, lineWidth: 1.5)
                }
                Annotation(elder.name, coordinate: coord, anchor: .bottom) {
                    Avatar(name: elder.name, tint: elder.tint, size: 38)
                        .overlay(Circle().stroke(.white, lineWidth: 3))
                        .shadow(radius: 4, y: 2)
                }
            }
            // Rebuilt (and recentred) when switching grandparent or when a new position arrives.
            .id("\(elder.id)-\(elder.latitude)-\(elder.longitude)")
            .frame(height: 220)

            HStack(spacing: 12) {
                Image(systemName: "location.fill")
                    .foregroundStyle(elder.tint)
                VStack(alignment: .leading, spacing: 2) {
                    // A2: rótulo de exterior solo con telemetría fresca.
                    Text(elder.exteriorFresco ? "Fuera de casa · GPS del móvil" : elder.locationName)
                        .font(.subheadline.weight(.semibold))
                    Text(caption)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Button {
                    let q = elder.name.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
                    if let url = URL(string: "https://maps.apple.com/?ll=\(elder.latitude),\(elder.longitude)&q=\(q)") {
                        openURL(url)
                    }
                } label: {
                    Label("Mapas", systemImage: "arrow.triangle.turn.up.right.diamond.fill")
                        .font(.footnote.weight(.semibold))
                }
                .buttonStyle(.bordered)
            }
            .padding(14)
        }
        .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
    }
}

struct CallCard: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile
    @Environment(\.openURL) private var openURL

    var body: some View {
        Card {
            Button {
                let digits = elder.phone.filter { $0.isNumber || $0 == "+" }
                if let url = URL(string: "tel:\(digits)") { openURL(url) }
            } label: {
                Label("Llamar a \(elder.name)", systemImage: "phone.fill")
                    .font(.headline)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 6)
            }
            .buttonStyle(.borderedProminent)
            .tint(Brand.callGreen)
            .disabled(elder.phone.isEmpty)

            if elder.phone.isEmpty {
                Text("Añade su número en «Su móvil» para llamarle desde aquí.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
        }
    }
}

struct QuietPlacesCard: View {
    @EnvironmentObject var store: FamilyStore
    let elder: ElderProfile
    let zones: [QuietGeofence]
    @Binding var adding: Bool

    var body: some View {
        Card {
            CardHeader(
                title: "Lugares en silencio",
                subtitle: "Al llegar, su móvil pasa a vibración. Al salir vuelve a sonar al máximo.",
                systemImage: "bell.slash.fill",
                tint: Brand.quiet
            )

            if zones.isEmpty {
                Text("Ningún lugar todavía. Por ejemplo, su iglesia o su centro de salud.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }

            ForEach(zones) { z in
                HStack(spacing: 12) {
                    Image(systemName: z.symbol)
                        .font(.body)
                        .foregroundStyle(.white)
                        .frame(width: 34, height: 34)
                        .background(Brand.quiet.gradient, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                    VStack(alignment: .leading, spacing: 2) {
                        Text(z.name).font(.subheadline.weight(.semibold))
                        Text("\(z.kindLabel) · radio de \(Int(z.radiusMeters)) m")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Menu {
                        Button("Quitar este lugar", systemImage: "trash", role: .destructive) {
                            withAnimation { store.deleteGeofence(z) }
                        }
                    } label: {
                        Image(systemName: "ellipsis.circle")
                            .font(.title3)
                            .foregroundStyle(.secondary)
                    }
                    .accessibilityLabel("Opciones de \(z.name)")
                }
            }

            Button {
                adding = true
            } label: {
                Label("Añadir un lugar", systemImage: "plus.circle.fill")
                    .font(.subheadline.weight(.semibold))
            }
            .tint(Brand.quiet)
        }
    }
}

struct AddPlaceSheet: View {
    @EnvironmentObject var store: FamilyStore
    @Environment(\.dismiss) private var dismiss
    let elder: ElderProfile

    @State private var name = ""
    @State private var kind = "church"
    @State private var radius: Double = 90
    @State private var pin: CLLocationCoordinate2D?
    @State private var position: MapCameraPosition = .automatic

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Nombre (p. ej. Parroquia San Pedro)", text: $name)
                    Picker("Tipo", selection: $kind) {
                        Label("Iglesia", systemImage: "building.columns.fill").tag("church")
                        Label("Médico", systemImage: "cross.case.fill").tag("clinic")
                    }
                    .pickerStyle(.segmented)
                }

                Section {
                    MapReader { proxy in
                        Map(position: $position) {
                            if let pin {
                                MapCircle(center: pin, radius: radius)
                                    .foregroundStyle(Brand.quiet.opacity(0.2))
                                    .stroke(Brand.quiet, lineWidth: 2)
                                Marker(name.isEmpty ? "Lugar" : name, coordinate: pin)
                                    .tint(Brand.quiet)
                            }
                        }
                        .onTapGesture { point in
                            if let c = proxy.convert(point, from: .local) {
                                withAnimation(.snappy) { pin = c }
                            }
                        }
                    }
                    .frame(height: 280)
                    .listRowInsets(EdgeInsets())

                    VStack(alignment: .leading) {
                        Text("Radio: \(Int(radius)) m").font(.subheadline)
                        Slider(value: $radius, in: 40...300, step: 10)
                    }
                } header: {
                    Text("Toca el mapa donde está el sitio")
                } footer: {
                    Text(pin == nil
                         ? "Aleja o acerca el mapa con dos dedos y toca encima del edificio."
                         : "No pongas el círculo encima de su casa: allí el móvil dejaría de sonar.")
                }
            }
            .navigationTitle("Nuevo lugar")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancelar") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Guardar") {
                        guard let pin else { return }
                        store.addGeofence(QuietGeofence(
                            elderId: elder.id,
                            name: name.trimmingCharacters(in: .whitespaces),
                            kind: kind, latitude: pin.latitude, longitude: pin.longitude,
                            radiusMeters: radius))
                        dismiss()
                    }
                    .disabled(pin == nil || name.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
            .onAppear {
                position = .region(MKCoordinateRegion(
                    center: CLLocationCoordinate2D(latitude: elder.latitude, longitude: elder.longitude),
                    latitudinalMeters: 1500, longitudinalMeters: 1500))
            }
        }
    }
}
