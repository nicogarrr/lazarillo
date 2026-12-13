import SwiftUI
import UIKit

/// Recibe el token APNs y lo pasa al store. Con el flag de registro
/// apagado (PushTokenCore.registrationEnabled, defecto) la app nunca
/// llama a registerForRemoteNotifications y este delegate no recibe
/// nada: iOS sigue sin notificar hasta que haya cuenta Apple +
/// entitlement aps-environment y se encienda el flag (028).
final class AppDelegate: NSObject, UIApplicationDelegate {
    var store: FamilyStore?

    func application(
        _ application: UIApplication,
        didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data
    ) {
        guard PushTokenCore.registrationEnabled, let store else { return }
        let hex = PushTokenCore.hexString(deviceToken)
        Task { @MainActor in await store.registerPushToken(hexToken: hex) }
    }

    func application(
        _ application: UIApplication,
        didFailToRegisterForRemoteNotificationsWithError error: Error
    ) {
        // Sin token no hay push: la app sigue mostrando avisos al abrir.
        // No se registra el error con datos del dispositivo.
    }
}

@main
struct LazarilloOSFamiliaApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @StateObject private var store = FamilyStore()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .onAppear {
                    appDelegate.store = store
                    store.maybeRegisterPushToken()
                }
        }
    }
}
