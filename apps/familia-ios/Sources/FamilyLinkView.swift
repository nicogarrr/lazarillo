import SwiftUI
import UIKit

/// Código de vinculación del móvil del mayor (migración 010) con su caducidad.
struct DeviceInvite {
    let code: String
    let expiresAt: Date
}

/// «Familia y LazarilloOS»: enlaza esta cuenta con la familia y da de alta a los mayores, sin
/// tocar SQL (migración 008). Espejo de FamilyLinkDialog.java en Android:
///
///   1. Sin cuenta: crear cuenta (signup de Supabase Auth) o entrar con email y contraseña.
///   2. Con cuenta pero sin familia: «Crear mi familia» (quedas admin) o «Unirme con un
///      código» (quedas viewer; el código lo ve quien ya está dentro, en Android o iPhone).
///   3. En familia: código de invitación para compartir, lista de mayores y, si eres admin,
///      «Dar de alta un mayor»: crea la ficha y devuelve el id que va en
///      LAZARILLO_ELDER_ID del .env al provisionar el móvil por USB.
///
/// La lógica comprobable (validaciones, ids y mensajes) vive en FamilyLinkText, espejo de
/// FamilyLinkCore (cubierto por tests de host en Android). Nunca registra contraseñas ni claves.
struct FamilyLinkView: View {
    @EnvironmentObject var store: FamilyStore
    @Environment(\.dismiss) private var dismiss

    @State private var loaded = false
    @State private var loadError: String?
    @State private var state: LinkState?
    @State private var busy = false

    @State private var email = ""
    @State private var password = ""
    @State private var signupDone = false
    @State private var familyName = ""
    @State private var joinCode = ""
    @State private var elderName = ""
    @State private var elderAge = ""
    @State private var invites: [String: DeviceInvite] = [:]

    var body: some View {
        NavigationStack {
            Form {
                if !store.isCloudConfigured {
                    Section {
                        Text("Primero conecta la nube: guarda la dirección y la clave pública de Supabase en «Conexión con los móviles».")
                    }
                } else if store.authEmail.isEmpty || store.authPassword.isEmpty {
                    accountSections
                } else if !loaded {
                    Section { ProgressView("Cargando…") }
                } else if let loadError {
                    Section {
                        Text(loadError)
                        Button("Reintentar") { Task { await load() } }
                    }
                } else if let state {
                    familySections(state)
                } else {
                    noFamilySections
                }
            }
            .navigationTitle("Familia y LazarilloOS")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Hecho") { dismiss() }
                }
            }
            .task {
                email = store.authEmail
                password = store.authPassword
                if store.isCloudConfigured && !store.authEmail.isEmpty && !store.authPassword.isEmpty {
                    await load()
                }
            }
        }
    }

    // MARK: 1. Cuenta (signup / login)

    @ViewBuilder private var accountSections: some View {
        Section {
            Text("Para enlazar el móvil de un mayor necesitas tu cuenta: es la que te deja ver solo a tu familia. Si ya la tienes, entra; si no, créala aquí.")
        }
        Section("Tu cuenta") {
            TextField("Tu email", text: $email)
                .textContentType(.emailAddress)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .keyboardType(.emailAddress)
            SecureField("Contraseña (mínimo 6 caracteres)", text: $password)
            Button {
                busy = true
                Task {
                    await store.saveCloudCredentials(url: store.supabaseUrl, key: store.supabaseKey,
                                                     email: email, password: password)
                    busy = false
                    await load()
                }
            } label: {
                HStack { Text("Entrar"); if busy { Spacer(); ProgressView() } }
            }
            .disabled(busy || email.isEmpty || password.isEmpty)
            Button("Crear cuenta") { Task { await signUp() } }
                .disabled(busy || email.isEmpty || password.count < 6)
        } footer: {
            Text("La cuenta se guarda en «Conexión con los móviles» y sirve para todo lo demás (contactos, medicinas y ajustes).")
        }
        if signupDone {
            Section {
                Text("Cuenta creada. Revisa tu correo para confirmarla y después vuelve aquí y entra con tu email y contraseña.")
            }
        }
    }

    private func signUp() async {
        busy = true
        let r = await store.signUp(email: email.trimmingCharacters(in: .whitespacesAndNewlines),
                                   password: password)
        busy = false
        if let error = r.error {
            store.showToast(error, kind: .warning)
            return
        }
        guard (200..<300).contains(r.status) else {
            store.showToast(FamilyLinkText.describeError(status: r.status, body: r.body)
                            + " ¿Ya tienes una? Prueba «Entrar».", kind: .warning)
            return
        }
        if FamilyLinkText.hasSession(r.body) {
            // Confirmación por email desactivada: la cuenta ya entra sola.
            await store.saveCloudCredentials(url: store.supabaseUrl, key: store.supabaseKey,
                                             email: email, password: password)
            await load()
        } else {
            signupDone = true
        }
    }

    // MARK: 2. Sin familia: crear o unirse

    @ViewBuilder private var noFamilySections: some View {
        Section {
            Text("Tu cuenta aún no está en ninguna familia. Crea la tuya o entra en la de tu familia con su código.")
        }
        Section("Crear mi familia") {
            TextField("Nombre (p. ej. Familia García)", text: $familyName)
            Button("Crear familia") {
                let name = familyName.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !name.isEmpty else {
                    store.showToast("Escribe un nombre para la familia.", kind: .info)
                    return
                }
                run("lazarillo_create_family", ["p_name": name]) { _ in
                    store.showToast("Familia creada. Ya eres admin.")
                    await load()
                }
            }
            .disabled(busy || familyName.trimmingCharacters(in: .whitespaces).isEmpty)
        } footer: {
            Text("Quedas como admin: puedes dar de alta mayores y compartir el código de invitación.")
        }
        Section("Unirme con un código") {
            TextField("Código de invitación", text: $joinCode)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
            Button("Unirme") {
                let code = joinCode.trimmingCharacters(in: .whitespacesAndNewlines)
                guard FamilyLinkText.validInviteCode(code) else {
                    store.showToast("Ese código no tiene buena pinta: 4-32 letras o números.", kind: .info)
                    return
                }
                Task { await joinFamily(code) }
            }
            .disabled(busy || joinCode.trimmingCharacters(in: .whitespaces).isEmpty)
        } footer: {
            Text("El código lo ves en esta misma pantalla en el móvil de quien ya está en la familia (Android o iPhone). Al unirte quedas como viewer: ves todo, pero solo un admin da de alta mayores.")
        }
    }

    // MARK: 3. En familia: estado + alta de lazarillo

    @ViewBuilder private func familySections(_ st: LinkState) -> some View {
        Section {
            LabeledContent("Familia", value: st.familyName.isEmpty ? "Tu familia" : st.familyName)
            LabeledContent("Tu rol", value: st.role)
            LabeledContent("Miembros", value: "\(st.members)")
        }
        if !st.inviteCode.isEmpty {
            Section("Código de invitación") {
                Text(st.inviteCode)
                    .font(.title3.monospaced().bold())
                    .textSelection(.enabled)
            } footer: {
                Text("Compártelo con tu familia: en su app (Android o iPhone) entran en «Familia y LazarilloOS» › «Unirme con un código», cada uno con su propia cuenta.")
            }
        }
        Section("Mayores enlazados") {
            if st.elders.isEmpty {
                Text("Aún no hay ningún mayor enlazado.")
            } else {
                ForEach(st.elders, id: \.id) { e in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(e.name + (e.age >= 0 ? ", \(e.age) años" : "") + " · id «\(e.id)»")
                        if let payload = familyPayload(for: e, state: st) {
                            Text(FamilyLinkPayload.deepLink(payload))
                                .font(.caption.monospaced())
                                .textSelection(.enabled)
                                .lineLimit(2)
                            HStack {
                                ShareLink(item: FamilyLinkPayload.shareText(payload)) {
                                    Label("Compartir datos", systemImage: "square.and.arrow.up")
                                }
                                Button("Copiar datos") {
                                    UIPasteboard.general.string = FamilyLinkPayload.shareText(payload)
                                    store.showToast("Datos copiados: enlace y JSON, sin claves privadas.")
                                }
                            }
                        }
                    }
                    .padding(.vertical, 4)
                }
            }
        } footer: {
            Text("Los datos de vinculación llevan la dirección, la clave anon pública de Supabase, la familia, el mayor, su perfil y el código de un solo uso. Nunca llevan service_role, contraseñas, .env ni claves de firma. Esta app copia y comparte el payload; el QR se genera aparte (ver docs/QR-PROVISIONING.md).")
        }
        if st.isAdmin && !st.elders.isEmpty {
            Section("Vincular el móvil de un mayor") {
                ForEach(st.elders, id: \.id) { e in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(e.name).font(.headline)
                        if let invite = invites[e.id] {
                            Text(invite.code)
                                .font(.title3.monospaced().bold())
                                .textSelection(.enabled)
                            Text("Caduca el \(Fmt.phoneDate(invite.expiresAt)) a las \(Fmt.hourMinute(invite.expiresAt)) (24 horas). Solo sirve una vez.")
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                            Button("Copiar código") {
                                UIPasteboard.general.string = invite.code
                                store.showToast("Código copiado.")
                            }
                        } else {
                            Button("Vincular móvil") {
                                Task { await requestInvite(e.id) }
                            }
                            .disabled(busy)
                        }
                    }
                    .padding(.vertical, 4)
                }
            } footer: {
                Text("En el móvil del mayor, durante el provisionado por USB, escribe este código. Si se pierde, genera otro: el anterior deja de valer.")
            }
        }
        if st.isAdmin {
            Section("Dar de alta un mayor") {
                TextField("Nombre del mayor (p. ej. Carmen)", text: $elderName)
                TextField("Edad (opcional)", text: $elderAge)
                    .keyboardType(.numberPad)
                Button("Dar de alta") { addElder() }
                    .disabled(busy || elderName.trimmingCharacters(in: .whitespaces).isEmpty)
            } footer: {
                Text("Crea la ficha del mayor y devuelve su id: ese id va en LAZARILLO_ELDER_ID del .env al provisionar su LazarilloOS por USB (scripts/provision_phone.sh y scripts/connect_cloud.sh). En cuanto el móvil se conecte, su batería y ubicación aparecen en la app.")
            }
        } else {
            Section {
                Text("Solo un admin puede dar de alta a un mayor. Si lo necesitas, pídeselo a quien creó la familia.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private func familyPayload(for elder: LinkState.Elder, state: LinkState) -> String? {
        let profile = store.elders.first(where: { $0.id == elder.id })?.effectiveProfile ?? "esencial"
        return FamilyLinkPayload.json(
            familyId: state.familyId,
            familyName: state.familyName,
            inviteCode: state.inviteCode,
            elderId: elder.id,
            elderName: elder.name,
            profile: profile,
            supabaseUrl: store.supabaseUrl,
            anonKey: store.supabaseKey,
            deviceClaimCode: invites[elder.id]?.code ?? "")
    }

    /// Unirse con functions/v1/family-join (rate limit en el servidor) manteniendo el bearer.
    private func joinFamily(_ code: String) async {
        busy = true
        let r = await store.edgeFunction("family-join", body: FamilyLinkText.joinBody(code))
        busy = false
        if let error = r.error {
            store.showToast(error, kind: .warning)
            return
        }
        guard (200..<300).contains(r.status) else {
            store.showToast(FamilyLinkText.describeError(status: r.status, body: r.body),
                            kind: .warning)
            return
        }
        store.showToast("Ya estás dentro de la familia.")
        await store.refresh()
        await load()
    }

    private func requestInvite(_ elderId: String) async {
        busy = true
        let r = await store.deviceInvite(elderId: elderId)
        busy = false
        if let error = r.error {
            store.showToast(error, kind: .warning)
            return
        }
        if let invite = r.invite {
            invites[elderId] = invite
        }
    }

    private func addElder() {
        let name = elderName.trimmingCharacters(in: .whitespacesAndNewlines)
        guard FamilyLinkText.validElderName(name) else {
            store.showToast("Escribe el nombre del mayor (al menos 2 letras).", kind: .info)
            return
        }
        var args: [String: Any] = ["p_name": name]
        if let fid = state?.familyId, !fid.isEmpty { args["p_family_id"] = fid }
        let ageText = elderAge.trimmingCharacters(in: .whitespaces)
        if let age = Int(ageText), !ageText.isEmpty { args["p_age"] = age }
        run("lazarillo_add_elder_in_family", args) { body in
            // El id lo genera el servidor (nombre normalizado + sufijo): sin oráculo de ids.
            let id = FamilyLinkText.parseElderId(body)
            store.showToast(id.isEmpty
                            ? "Alta lista. El id para el .env aparece en la ficha del mayor."
                            : "Alta lista: id «\(id)». Apúntalo para el .env del provisionado USB.")
            elderName = ""
            elderAge = ""
            await store.refresh()
            await load()
        }
    }

    // MARK: Carga y RPC

    private func load() async {
        loaded = false
        loadError = nil
        let r = await store.rpc("lazarillo_family_state", [:])
        if let error = r.error {
            loadError = error
        } else if !(200..<300).contains(r.status) {
            loadError = FamilyLinkText.describeError(status: r.status, body: r.body)
        } else {
            state = LinkState(r.body)
        }
        loaded = true
    }

    /// Una llamada RPC con toast de error; `onOk` solo se ejecuta si salió bien.
    private func run(_ fn: String, _ args: [String: Any],
                     onOk: @escaping (Any?) async -> Void) {
        busy = true
        Task {
            let r = await store.rpc(fn, args)
            busy = false
            if let error = r.error {
                store.showToast(error, kind: .warning)
                return
            }
            guard (200..<300).contains(r.status) else {
                store.showToast(FamilyLinkText.describeError(status: r.status, body: r.body), kind: .warning)
                return
            }
            await onOk(r.body)
        }
    }
}

// MARK: - Estado y lógica pura (espejo de FamilyLinkCore.java)

/// Estado de enlace devuelto por lazarillo_family_state().
struct LinkState {
    struct Elder {
        let id: String
        let name: String
        /// Edad en años; -1 cuando la ficha no la tiene.
        let age: Int
    }

    let familyId: String
    let familyName: String
    let inviteCode: String
    /// admin | viewer | device.
    let role: String
    let members: Int
    let elders: [Elder]

    var isAdmin: Bool { role == "admin" }

    /// nil cuando el usuario aún no está en ninguna familia (la RPC devuelve null).
    init?(_ body: Any?) {
        guard let o = body as? [String: Any] else { return nil }
        familyId = o["family_id"] as? String ?? ""
        familyName = o["family_name"] as? String ?? ""
        inviteCode = o["invite_code"] as? String ?? ""
        role = o["role"] as? String ?? ""
        members = (o["members"] as? Int) ?? 0
        elders = ((o["elders"] as? [[String: Any]]) ?? []).map {
            Elder(id: $0["id"] as? String ?? "",
                  name: $0["name"] as? String ?? "",
                  age: ($0["age"] as? Int) ?? -1)
        }
    }
}

/// Validaciones y mensajes en español, espejo de FamilyLinkCore (mismas reglas en Android).
enum FamilyLinkText {

    /// Código de invitación aceptable: 4-32 letras o dígitos (el servidor ignora las mayúsculas).
    static func validInviteCode(_ code: String) -> Bool {
        let c = code.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return c.range(of: "^[a-z0-9]{4,32}$", options: .regularExpression) != nil
    }

    /// Nombre de elder aceptable para el alta (la RPC pide al menos 2 letras; el id lo genera el servidor).
    static func validElderName(_ name: String) -> Bool {
        name.trimmingCharacters(in: .whitespacesAndNewlines).count >= 2
    }

    /// El id devuelto por rpc/lazarillo_add_elder (escalar JSON, p. ej. "carmen-a1b2c3").
    /// "" si el cuerpo no es un id con esa forma (nombre-sufijo hex).
    static func parseElderId(_ body: Any?) -> String {
        guard let b = body as? String,
              b.range(of: "^[a-z0-9][a-z0-9-]{1,30}[0-9a-f]{6}$", options: .regularExpression) != nil
        else { return "" }
        return b
    }

    /// Código de vinculación devuelto por rpc/lazarillo_device_invite: escalar JSON con 12 hex
    /// (la migración 010) o un objeto {"code","expires"} si el servidor lo envuelve.
    /// nil si el cuerpo no contiene un código válido.
    static func deviceInvite(from body: Any?) -> DeviceInvite? {
        var raw = ""
        var expires: Date?
        if let s = body as? String {
            raw = s
        } else if let o = body as? [String: Any] {
            raw = o["code"] as? String ?? ""
            if let exp = o["expires"] as? String { expires = parseISO(exp) }
        }
        let code = raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard code.range(of: "^[0-9a-f]{12}$", options: .regularExpression) != nil else { return nil }
        return DeviceInvite(code: code, expiresAt: expires ?? Date().addingTimeInterval(24 * 3600))
    }

    private static func parseISO(_ s: String) -> Date? {
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = fractional.date(from: s) { return d }
        let plain = ISO8601DateFormatter()
        plain.formatOptions = [.withInternetDateTime]
        return plain.date(from: s)
    }

    /// Cuerpo de functions/v1/family-join: {invite_code}.
    static func joinBody(_ code: String) -> [String: Any] {
        ["invite_code": code.trimmingCharacters(in: .whitespacesAndNewlines)]
    }

    /// Motivo en español para un fallo de las RPC de enlace, las Edge Functions o el alta de cuenta.
    static func describeError(status: Int, body: Any?) -> String {
        let o = body as? [String: Any]
        let msg = (o?["message"] as? String) ?? (o?["error"] as? String)
            ?? (o?["msg"] as? String) ?? ""
        if status == 429 || msg.lowercased().contains("rate limit")
            || msg.lowercased().contains("too many") {
            return "Demasiados intentos seguidos: espera un minuto y vuelve a probar."
        }
        if msg.contains("duplicate key") {
            return "Ese id ya está en uso en otra ficha; prueba con otro (p. ej. con el apellido)."
        }
        if !msg.isEmpty {
            // Los mensajes de las RPC ya vienen en español («código de invitación no válido», …).
            if msg.contains("código de invitación") || msg.contains("solo un admin")
                || msg.contains("id no válido") || msg.contains("nombre requerido")
                || msg.contains("auth requerida") || msg.contains("no se pudo")
                || msg.contains("demasiados") || msg.contains("borrar")
                || msg.contains("familia") || msg.contains("datos") {
                return msg.hasSuffix(".") ? msg : msg + "."
            }
            if msg.contains("User already registered") {
                return "Ya existe una cuenta con ese email: entra con tu contraseña."
            }
            if msg.contains("Password should be") {
                return "La contraseña es demasiado corta (mínimo 6 caracteres)."
            }
        }
        if status == 401 || status == 403 {
            return "Sin permiso: entra con tu cuenta en «Conexión con los móviles»."
        }
        return status > 0 ? "No se pudo completar (HTTP \(status))." : "No se pudo completar."
    }

    /// ¿La respuesta del alta de cuenta trae sesión? Solo si la confirmación por email está desactivada.
    static func hasSession(_ body: [String: Any]?) -> Bool {
        guard let token = body?["access_token"] as? String else { return false }
        return !token.isEmpty
    }
}
