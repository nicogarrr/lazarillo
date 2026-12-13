import Foundation
import SwiftUI
import UIKit

struct CloudSettingsView: View {
    @EnvironmentObject var store: FamilyStore
    @Environment(\.dismiss) private var dismiss
    @State private var url = ""
    @State private var key = ""
    @State private var email = ""
    @State private var password = ""
    @State private var busy = false
    @State private var dataBusy = false
    @State private var confirmReset = false
    @State private var confirmDelete = false
    @State private var activeSheet: ActiveSheet?

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    statusRow
                } footer: {
                    Text("La nube es el buzón entre este iPhone y los móviles de los mayores: aquí dejas contactos, medicinas y ajustes, y su móvil los recoge cada \(FamilyStore.phoneSyncMinutes) minutos y deja su batería y ubicación.")
                }

                Section("Supabase") {
                    TextField("https://xxxx.supabase.co", text: $url)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                    SecureField("Clave pública (anon)", text: $key)
                    TextField("Tu email (login Supabase Auth)", text: $email)
                        .textContentType(.emailAddress)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.emailAddress)
                    // La contraseña guardada NO se precarga en pantalla (029,
                    // espejo de Android): en blanco con el mismo email usa
                    // la guardada; con otro email hay que escribirla.
                    SecureField(store.authPassword.isEmpty
                                ? "Tu contraseña (login Supabase Auth)"
                                : "Tu contraseña (en blanco: usa la guardada)",
                                text: $password)
                    Button {
                        let trimmedEmail = email.trimmingCharacters(in: .whitespacesAndNewlines)
                        let resolved = password.isEmpty && trimmedEmail == store.authEmail
                            ? store.authPassword : password
                        if !trimmedEmail.isEmpty && resolved.isEmpty {
                            store.showToast("Escribe la contraseña de ese email.", kind: .warning)
                            return
                        }
                        busy = true
                        Task {
                            await store.saveCloudCredentials(url: url, key: key, email: email, password: resolved)
                            if case .ok = store.cloud { await store.refresh() }
                            busy = false
                        }
                    } label: {
                        HStack {
                            Text("Guardar y comprobar")
                            if busy { Spacer(); ProgressView() }
                        }
                    }
                    .disabled(busy || url.isEmpty || key.isEmpty)
                } footer: {
                    Text("La dirección y la clave están en Supabase, en Project Settings › API (usa la clave pública, anon o publishable, nunca la secreta). El email y la contraseña son tu usuario de Supabase Auth: desde la migración 004 la clave sola ya no lee ni escribe nada. ¿Sin cuenta? Se crea en «Familia y LazarilloOS».")
                }

                Section("Familia y LazarilloOS") {
                    Button("Crear familia, unirse con código o dar de alta a un mayor") {
                        activeSheet = .familyLink
                    }
                } footer: {
                    Text("Aquí se enlaza la familia con el LazarilloOS: crear la familia, sumar a alguien con el código de invitación y dar de alta al mayor (su id va en el .env del provisionado USB).")
                }

                Section("Mis datos") {
                    Button {
                        exportData()
                    } label: {
                        HStack {
                            Text("Exportar mis datos")
                            if dataBusy { Spacer(); ProgressView() }
                        }
                    }
                    .disabled(dataBusy || busy || !store.isCloudConfigured)
                    Button("Borrar mis datos", role: .destructive) { confirmDelete = true }
                        .disabled(dataBusy || busy || !store.isCloudConfigured)
                } footer: {
                    Text("Exportar genera una copia JSON de tus datos y abre el menú para guardarla o compartirla. Borrar elimina tus datos y tu pertenencia a la familia en la nube; si la función account-delete está desplegada, también la cuenta de acceso. Si no lo está, la cuenta Auth requiere soporte.")
                }

                if store.isCloudConfigured {
                    Section {
                        Button("Desconectar", role: .destructive) {
                            store.disconnectCloud()
                            url = ""
                            key = ""
                            email = ""
                            password = ""
                        }
                    }
                }

                Section {
                    Button("Volver a los datos de ejemplo", role: .destructive) { confirmReset = true }
                } footer: {
                    Text("Borra de este iPhone los contactos, medicinas, fotos y lugares que hayas añadido en las pruebas.")
                }
            }
            .navigationTitle("Conexión con los móviles")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Hecho") { dismiss() }
                }
            }
            .confirmationDialog("¿Borrar lo añadido en las pruebas?", isPresented: $confirmReset, titleVisibility: .visible) {
                Button("Borrar y volver al ejemplo", role: .destructive) { store.resetToSample() }
            }
            .confirmationDialog("¿Borrar todos tus datos?", isPresented: $confirmDelete, titleVisibility: .visible) {
                Button("Borrar mis datos", role: .destructive) { deleteData() }
            } message: {
                Text("Se borrarán tus datos y tu pertenencia a la familia en la nube. Esto no se puede deshacer. En esta app se restaurará la familia de ejemplo.")
            }
            .sheet(item: $activeSheet) { sheet in
                switch sheet {
                case .familyLink:
                    FamilyLinkView()
                case .shareText(let text):
                    ActivityView(items: [text])
                case .shareFile(let url):
                    ActivityView(items: [url])
                }
            }
            .onAppear {
                url = store.supabaseUrl
                key = store.supabaseKey
                email = store.authEmail
                password = "" // nunca precargar la guardada (029)
            }
        }
    }

    private func exportData() {
        guard !dataBusy else { return }
        dataBusy = true
        Task {
            let r = await store.exportMyData()
            dataBusy = false
            if let text = r.text {
                if let url = Self.writeExportFile(text) {
                    activeSheet = .shareFile(url)
                } else {
                    activeSheet = .shareText(text)
                }
            } else {
                store.showToast("No se pudieron exportar tus datos: \(r.error ?? "error inesperado.")",
                                kind: .warning)
            }
        }
    }

    private func deleteData() {
        guard !dataBusy else { return }
        dataBusy = true
        Task {
            let outcome = await store.deleteMyData()
            dataBusy = false
            store.showToast(outcome.message,
                            kind: outcome.dataDeleted ? .success : .warning)
            if outcome.dataDeleted { dismiss() }
        }
    }

    /// Copia temporal del JSON para que «Guardar en Archivos» y el resto lo reciban como fichero.
    private static func writeExportFile(_ text: String) -> URL? {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        let name = "lazarilloos-mis-datos-\(f.string(from: Date())).json"
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(name)
        guard let data = text.data(using: .utf8) else { return nil }
        do {
            try data.write(to: url, options: .atomic)
            return url
        } catch {
            return nil
        }
    }

    @ViewBuilder private var statusRow: some View {
        switch store.cloud {
        case .notConfigured:
            Label {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Sin conectar").font(.headline)
                    Text("Todo lo que hagas se guarda solo en este iPhone.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            } icon: { Image(systemName: "icloud.slash").foregroundStyle(.orange) }
        case .untested:
            Label("Guardada, sin comprobar", systemImage: "icloud")
        case .ok(let at):
            Label {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Conectada").font(.headline)
                    Text("Comprobado \(Fmt.relative(at))").font(.footnote).foregroundStyle(.secondary)
                }
            } icon: { Image(systemName: "checkmark.icloud.fill").foregroundStyle(Brand.callGreen) }
        case .failed(let why):
            Label {
                VStack(alignment: .leading, spacing: 2) {
                    Text("No funciona").font(.headline)
                    Text(why).font(.footnote).foregroundStyle(.secondary)
                }
            } icon: { Image(systemName: "exclamationmark.icloud.fill").foregroundStyle(Brand.danger) }
        }
    }
}

private enum ActiveSheet: Identifiable {
    case familyLink
    case shareText(String)
    case shareFile(URL)

    var id: String {
        switch self {
        case .familyLink: return "family-link"
        case .shareText: return "share-text"
        case .shareFile: return "share-file"
        }
    }
}

private struct ActivityView: UIViewControllerRepresentable {
    let items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}
