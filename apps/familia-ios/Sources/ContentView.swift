import SwiftUI

struct ContentView: View {
    @EnvironmentObject var store: FamilyStore
    @State private var tab = 0
    @State private var showCloud = false

    var body: some View {
        TabView(selection: $tab) {
            FamilyScreen(title: "Estado", showCloud: $showCloud) { StatusTab(showCloud: $showCloud) }
                .tabItem { Label("Estado", systemImage: "heart.text.square.fill") }
                .tag(0)
            FamilyScreen(title: "Contactos", showCloud: $showCloud) { ContactsTab() }
                .tabItem { Label("Contactos", systemImage: "person.2.fill") }
                .tag(1)
            FamilyScreen(title: "Medicinas", showCloud: $showCloud) { RemindersTab() }
                .tabItem { Label("Medicinas", systemImage: "pills.fill") }
                .tag(2)
            FamilyScreen(title: "Agenda", showCloud: $showCloud) { AgendaTab() }
                .tabItem { Label("Agenda", systemImage: "calendar") }
                .tag(3)
            FamilyScreen(title: "Su móvil", showCloud: $showCloud) { PhoneTab() }
                .tabItem { Label("Su móvil", systemImage: "iphone.gen3") }
                .tag(4)
            FamilyScreen(title: "Avisos", showCloud: $showCloud) { AlertsTab() }
                .tabItem { Label("Avisos", systemImage: "bell.fill") }
                .tag(5)
        }
        .tint(Brand.accent)
        .toggleStyle(SwitchToggleStyle(tint: Brand.callGreen))
        .overlay(alignment: .top) { ToastView().padding(.top, 4) }
        .sheet(isPresented: $showCloud) { CloudSettingsView() }
        .task {
            // Auto-refresh cada 60 s sin solapar: el bucle espera a que termine el anterior.
            while !Task.isCancelled {
                await store.refresh()
                try? await Task.sleep(nanoseconds: 60_000_000_000)
            }
        }
        .environment(\.locale, Fmt.es)
    }
}

/// Estado sin mayores (nube conectada pero sin fichas): nunca se muestran los seeds.
struct EmptyFamilyView: View {
    var body: some View {
        ContentUnavailableView {
            Label("Sin mayores", systemImage: "person.2.slash")
        } description: {
            Text("La nube no tiene todavía ninguna ficha. Un admin puede dar de alta al mayor en «Familia y LazarilloOS»; en cuanto exista, aparecerá aquí.")
        }
    }
}

/// Shared chrome for every tab: title, cloud status button and the grandparent picker.
struct FamilyScreen<Content: View>: View {
    @EnvironmentObject var store: FamilyStore
    let title: String
    @Binding var showCloud: Bool
    @ViewBuilder var content: Content

    var body: some View {
        NavigationStack {
            content
                .safeAreaInset(edge: .top, spacing: 0) {
                    ElderPicker()
                        .background(.bar)
                        .overlay(alignment: .bottom) { Divider() }
                }
                .navigationTitle(title)
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        CloudButton { showCloud = true }
                    }
                }
        }
    }
}

struct CloudButton: View {
    @EnvironmentObject var store: FamilyStore
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            switch store.cloud {
            case .notConfigured:
                Label("Sin nube", systemImage: "icloud.slash").foregroundStyle(.orange)
            case .untested:
                Label("Nube sin comprobar", systemImage: "icloud").foregroundStyle(.secondary)
            case .ok:
                Label("Nube conectada", systemImage: "checkmark.icloud.fill").foregroundStyle(Brand.callGreen)
            case .failed:
                Label("Fallo de la nube", systemImage: "exclamationmark.icloud.fill").foregroundStyle(Brand.danger)
            }
        }
        .accessibilityHint("Abre la conexión con los móviles")
    }
}

// MARK: - Grandparent picker

struct ElderPicker: View {
    @EnvironmentObject var store: FamilyStore

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(store.elders) { elder in
                        ElderChip(elder: elder, selected: elder.id == store.selectedElderId,
                                  noData: store.hasLiveData && !store.isLive(elder)) {
                            withAnimation(.snappy) { store.selectedElderId = elder.id }
                        }
                        .id(elder.id)
                    }
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 10)
            }
            .onAppear { proxy.scrollTo(store.selectedElderId, anchor: .center) }
        }
        .sensoryFeedback(.selection, trigger: store.selectedElderId)
    }
}

struct ElderChip: View {
    let elder: ElderProfile
    let selected: Bool
    /// Cloud connected but this grandparent's phone has not reported yet.
    var noData = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Avatar(name: elder.name, tint: elder.tint, size: 38)
                    .overlay(alignment: .bottomTrailing) {
                        Circle()
                            .fill(noData ? Color.gray : (elder.morningCheckinDone ? Brand.callGreen : .orange))
                            .frame(width: 12, height: 12)
                            .overlay(Circle().stroke(Color(.systemBackground), lineWidth: 2))
                    }
                VStack(alignment: .leading, spacing: 2) {
                    Text(elder.name)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.primary)
                    if noData {
                        Text("Sin datos").font(.caption).foregroundStyle(.secondary)
                    } else {
                    HStack(spacing: 4) {
                        Image(systemName: Fmt.batterySymbol(elder.batteryPercent, charging: elder.isCharging))
                            .foregroundStyle(Fmt.batteryTint(elder.batteryPercent, charging: elder.isCharging))
                        Text("\(elder.batteryPercent) %")
                        if elder.inQuietMode {
                            Image(systemName: "bell.slash.fill").foregroundStyle(Brand.quiet)
                        }
                    }
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    }
                }
            }
            .padding(.leading, 6)
            .padding(.trailing, 14)
            .padding(.vertical, 6)
            .background(
                Capsule().fill(selected ? elder.tint.opacity(0.14) : Color(.tertiarySystemFill))
            )
            .overlay(Capsule().strokeBorder(selected ? elder.tint : .clear, lineWidth: 2))
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

// MARK: - Toast

struct ToastView: View {
    @EnvironmentObject var store: FamilyStore

    var body: some View {
        ZStack {
            if let toast = store.toast {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: icon(toast.kind))
                        .font(.headline)
                        .foregroundStyle(tint(toast.kind))
                    Text(toast.text)
                        .font(.subheadline)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                }
                .padding(14)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .strokeBorder(tint(toast.kind).opacity(0.35), lineWidth: 1)
                )
                .shadow(color: .black.opacity(0.12), radius: 12, y: 4)
                .padding(.horizontal, 16)
                .transition(.move(edge: .top).combined(with: .opacity))
                .onTapGesture { store.toast = nil }
                .id(toast.id)
            }
        }
        .animation(.spring(duration: 0.35), value: store.toast)
        .sensoryFeedback(.success, trigger: store.toast?.id) { _, new in new != nil && store.toast?.kind == .success }
    }

    private func icon(_ kind: Toast.Kind) -> String {
        switch kind {
        case .success: return "checkmark.circle.fill"
        case .info: return "icloud.slash.fill"
        case .warning: return "exclamationmark.triangle.fill"
        }
    }

    private func tint(_ kind: Toast.Kind) -> Color {
        switch kind {
        case .success: return Brand.callGreen
        case .info: return .orange
        case .warning: return Brand.danger
        }
    }
}
