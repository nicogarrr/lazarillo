import SwiftUI

@main
struct AbueloOSFamiliaApp: App {
    @StateObject private var store = FamilyStore()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
        }
    }
}
