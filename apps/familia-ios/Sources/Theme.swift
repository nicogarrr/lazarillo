import SwiftUI
import UIKit

/// Colours shared with LazarilloOS on the phone (lazarilloos/res/values/colors.xml),
/// so the preview in this app looks like what the grandparent really sees.
enum Brand {
    /// Marca del producto: única fuente del nombre visible en iOS (ver docs/MARCA.md).
    /// Los identificadores internos (bundle, directorios, nombres de tipo) usan Lazarillo.
    static let name = "LazarilloOS"
    static let familyAppName = "LazarilloOS Familia"
    static let night = Color(hex: 0x0F172A)
    /// App accent: Lazarillo navy in light mode, pale slate in dark mode (navy vanishes on black).
    static let accent = Color(light: 0x0F172A, dark: 0xE2E8F0)
    /// Text/icons drawn on top of `accent`.
    static let onAccent = Color(light: 0xFFFFFF, dark: 0x0F172A)
    static let callGreen = Color(hex: 0x15803D)
    static let photosBlue = Color(hex: 0x0369A1)
    static let cameraSlate = Color(hex: 0x1E293B)
    static let radioWarm = Color(hex: 0x9A3412)
    static let bankNavy = Color(hex: 0x1D4ED8)
    static let whatsappGreen = Color(hex: 0x128C7E)
    static let danger = Color(hex: 0xDC2626)
    static let quiet = Color(hex: 0x7C3AED)
    static let speedDial: [Color] = [Color(hex: 0x1D4ED8), Color(hex: 0x047857), Color(hex: 0xB45309)]

    /// One stable colour per grandparent, used for avatars and the selected chip.
    static func tint(for elderId: String) -> Color {
        switch elderId {
        case "carmen": return Color(hex: 0xBE185D)
        case "paco": return Color(hex: 0x047857)
        case "manolo": return Color(hex: 0x1D4ED8)
        case "pilar": return Color(hex: 0xC2410C)
        default:
            let palette = [Color(hex: 0x6D28D9), Color(hex: 0x0E7490), Color(hex: 0xA16207)]
            let sum = elderId.unicodeScalars.reduce(0) { $0 + Int($1.value) }
            return palette[sum % palette.count]
        }
    }
}

/// Illustrations copied from LazarilloOS (lazarilloos/build/res-gen/drawable-nodpi, made by
/// lazarilloos/tools/make_assets.py) so the previews show exactly what the grandparent sees.
enum LazarilloArt {
    private static var cache: [String: UIImage] = [:]

    static func image(_ name: String) -> UIImage? {
        // An empty name would match the first .jpg in the bundle.
        guard !name.isEmpty else { return nil }
        if let hit = cache[name] { return hit }
        guard let url = Bundle.main.url(forResource: name, withExtension: "jpg"),
              let img = UIImage(contentsOfFile: url.path) else { return nil }
        cache[name] = img
        return img
    }

    /// Same rule as Ui.avatarDrawableForName on the phone: contacts without a photo whose
    /// name mentions hijos / nietos / casa get the matching illustration.
    static func avatar(for name: String) -> UIImage? {
        avatarKey(for: name).flatMap(image)
    }

    /// Which illustration the phone uses for this name, or nil if it shows initials.
    static func avatarKey(for name: String) -> String? {
        let lower = name.lowercased()
        if lower.contains("hij") { return "nb_avatar_hijos" }
        if lower.contains("niet") { return "nb_avatar_nietos" }
        if lower.contains("casa") || lower.contains("hogar") { return "nb_avatar_casa" }
        return nil
    }
}

extension Color {
    /// A colour that follows the system light/dark appearance.
    init(light: UInt32, dark: UInt32) {
        func ui(_ hex: UInt32) -> UIColor {
            UIColor(red: CGFloat((hex >> 16) & 0xFF) / 255,
                    green: CGFloat((hex >> 8) & 0xFF) / 255,
                    blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
        }
        self.init(uiColor: UIColor { $0.userInterfaceStyle == .dark ? ui(dark) : ui(light) })
    }

    init(hex: UInt32) {
        self.init(
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255
        )
    }
}

// MARK: - Small building blocks

struct Card<Content: View>: View {
    var padding: CGFloat = 16
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 12) { content }
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: 22, style: .continuous)
                    .fill(Color(.secondarySystemGroupedBackground))
            )
    }
}

struct CardHeader: View {
    let title: String
    var subtitle: String? = nil
    var systemImage: String? = nil
    var tint: Color = .accentColor

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            if let systemImage {
                Image(systemName: systemImage)
                    .font(.headline)
                    .foregroundStyle(tint)
                    .frame(width: 24)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.headline)
                if let subtitle {
                    Text(subtitle)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

struct Pill: View {
    let text: String
    var systemImage: String? = nil
    var tint: Color = .accentColor

    var body: some View {
        HStack(spacing: 4) {
            if let systemImage { Image(systemName: systemImage) }
            Text(text)
        }
        .font(.caption.weight(.semibold))
        .lineLimit(1)
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .foregroundStyle(tint)
        .background(tint.opacity(0.14), in: Capsule())
    }
}

struct Avatar: View {
    let name: String
    let tint: Color
    var image: UIImage? = nil
    var size: CGFloat = 44

    var body: some View {
        ZStack {
            Circle().fill(tint.gradient)
            if let image {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFill()
            } else {
                Text(Self.initials(name))
                    .font(.system(size: size * 0.38, weight: .bold, design: .rounded))
                    .foregroundStyle(.white)
            }
        }
        .frame(width: size, height: size)
        .clipShape(Circle())
        .accessibilityHidden(true)
    }

    static func initials(_ name: String) -> String {
        let parts = name.split(separator: " ").prefix(2)
        let letters = parts.compactMap { $0.first.map(String.init) }.joined()
        return letters.isEmpty ? "?" : letters.uppercased()
    }
}

struct StatTile: View {
    let systemImage: String
    let value: String
    let caption: String
    var tint: Color = .accentColor

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Image(systemName: systemImage)
                .font(.title3)
                .foregroundStyle(tint)
            Text(value)
                .font(.headline)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            Text(caption)
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(tint.opacity(0.1), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}

/// Floating "add" button that sits above the tab bar.
struct AddButton: View {
    let title: String
    let action: () -> Void

    var body: some View {
        HStack {
            Spacer()
            Button(action: action) {
                Label(title, systemImage: "plus")
                    .font(.headline)
                    .foregroundStyle(Brand.onAccent)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 6)
            }
            .buttonStyle(.borderedProminent)
            .buttonBorderShape(.capsule)
            .tint(Brand.accent)
            .shadow(color: .black.opacity(0.18), radius: 10, y: 4)
        }
        .padding(.horizontal, 16)
        .padding(.bottom, 8)
    }
}

// MARK: - Formatting helpers

enum Fmt {
    static let es = Locale(identifier: "es_ES")

    static func batterySymbol(_ percent: Int, charging: Bool) -> String {
        if charging { return "battery.100percent.bolt" }
        switch percent {
        case 88...: return "battery.100percent"
        case 63..<88: return "battery.75percent"
        case 38..<63: return "battery.50percent"
        case 13..<38: return "battery.25percent"
        default: return "battery.0percent"
        }
    }

    static func batteryTint(_ percent: Int, charging: Bool) -> Color {
        if charging { return Brand.callGreen }
        if percent < 20 { return Brand.danger }
        if percent < 40 { return .orange }
        return Brand.callGreen
    }

    static func hourMinute(_ date: Date) -> String {
        let f = DateFormatter()
        f.locale = es
        f.dateFormat = "HH:mm"
        return f.string(from: date)
    }

    static func relative(_ date: Date) -> String {
        // Just now (or a clock a few seconds ahead): "dentro de 0 segundos" reads wrong.
        if Date().timeIntervalSince(date) < 45 { return "ahora mismo" }
        let f = RelativeDateTimeFormatter()
        f.locale = es
        f.unitsStyle = .full
        return f.localizedString(for: date, relativeTo: Date())
    }

    static func phoneDate(_ date: Date) -> String {
        let f = DateFormatter()
        f.locale = es
        f.dateFormat = "EEEE, d MMM"
        let s = f.string(from: date).replacingOccurrences(of: ".", with: "")
        return s.prefix(1).uppercased() + s.dropFirst()
    }
}
