import SwiftUI

@main
struct LazarilloOSFamiliaApp: App {
    @StateObject private var store = FamilyStore()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
        }
    }
}
