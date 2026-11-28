import SwiftUI

extension Color {
    init(hex: String) {
        var s = hex.trimmingCharacters(in: .whitespaces)
        if s.hasPrefix("#") { s.removeFirst() }
        var v: UInt64 = 0
        Scanner(string: s).scanHexInt64(&v)
        let r, g, b: Double
        if s.count == 3 {
            r = Double((v >> 8) & 0xF) / 15; g = Double((v >> 4) & 0xF) / 15; b = Double(v & 0xF) / 15
        } else {
            r = Double((v >> 16) & 0xFF) / 255; g = Double((v >> 8) & 0xFF) / 255; b = Double(v & 0xFF) / 255
        }
        self.init(.sRGB, red: r, green: g, blue: b, opacity: 1)
    }
}

/// Rebel Run design tokens (mirrors the web app's tokens.css).
enum Theme {
    static let space0 = Color(hex: "#03040b")
    static let space1 = Color(hex: "#070a18")
    static let space2 = Color(hex: "#0c1226")
    static let panel = Color(.sRGB, red: 13 / 255, green: 19 / 255, blue: 40 / 255, opacity: 0.78)
    static let panelStrong = Color(.sRGB, red: 16 / 255, green: 24 / 255, blue: 50 / 255, opacity: 0.94)
    static let line = Color(.sRGB, red: 150 / 255, green: 185 / 255, blue: 1, opacity: 0.14)
    static let lineStrong = Color(.sRGB, red: 150 / 255, green: 185 / 255, blue: 1, opacity: 0.28)
    static let text = Color(hex: "#e9efff")
    static let textDim = Color(hex: "#a3afcf")
    static let textFaint = Color(hex: "#7a86ad")
    static let gold = Color(hex: "#ffd95a")
    static let ok = Color(hex: "#4dffa0")
    static let warn = Color(hex: "#ffb547")
    static let danger = Color(hex: "#ff5d6c")
    static let violet = Color(hex: "#b77bff")

    static let radiusSm: CGFloat = 10
    static let radiusMd: CGFloat = 16
    static let radiusLg: CGFloat = 22
    static let gutter: CGFloat = 16

    static let bladeOrder = ["cyan", "emerald", "violet", "amber", "crimson", "solar", "nebula", "frost"]
    static let freeBlades = ["cyan", "emerald", "violet", "amber", "crimson"]

    static func blade(_ name: String) -> Color {
        switch name {
        case "emerald": return Color(hex: "#4dff9a")
        case "violet": return Color(hex: "#b98bff")
        case "amber": return Color(hex: "#ffc94d")
        case "crimson": return Color(hex: "#ff4d64")
        case "solar": return Color(hex: "#ffe9a8")
        case "nebula": return Color(hex: "#ff5fd2")
        case "frost": return Color(hex: "#d6f3ff")
        default: return Color(hex: "#49e6ff")
        }
    }

    static func bladeInk(_ name: String) -> Color {
        switch name {
        case "emerald": return Color(hex: "#021a0c")
        case "violet": return Color(hex: "#12062a")
        case "amber": return Color(hex: "#1c1202")
        case "crimson": return Color(hex: "#1d0207")
        case "solar": return Color(hex: "#1d1600")
        case "nebula": return Color(hex: "#22021a")
        case "frost": return Color(hex: "#031a24")
        default: return Color(hex: "#021219")
        }
    }

    static func level(_ level: String?) -> Color {
        switch level {
        case "green": return ok
        case "amber": return warn
        case "red": return danger
        default: return textDim
        }
    }

    static func tier(_ tier: String) -> Color {
        switch tier {
        case "silver": return Color(hex: "#cfd8ea")
        case "gold": return gold
        case "legendary": return Color(hex: "#ff8af0")
        default: return Color(hex: "#e0a26a")
        }
    }
}

/// Bundled fonts: Oxanium (display) and Exo 2 (body), both SIL OFL.
enum AppFont {
    static func display(_ size: CGFloat, _ weight: Font.Weight = .bold, relativeTo style: Font.TextStyle = .title) -> Font {
        let name: String
        switch weight {
        case .heavy, .black: name = "Oxanium-ExtraBold"
        case .semibold, .medium, .regular: name = "Oxanium-SemiBold"
        default: name = "Oxanium-Bold"
        }
        return .custom(name, size: size, relativeTo: style)
    }

    static func body(_ size: CGFloat = 16, _ weight: Font.Weight = .regular, relativeTo style: Font.TextStyle = .body) -> Font {
        let name: String
        switch weight {
        case .medium: name = "Exo2-Medium"
        case .semibold: name = "Exo2-SemiBold"
        case .bold, .heavy, .black: name = "Exo2-Bold"
        default: name = "Exo2-Regular"
        }
        return .custom(name, size: size, relativeTo: style)
    }

    static func kicker(_ size: CGFloat = 12) -> Font { display(size, .semibold, relativeTo: .caption) }
}

private struct BladeKey: EnvironmentKey { static let defaultValue = "cyan" }

extension EnvironmentValues {
    /// The pilot's chosen accent ("blade") colour name.
    var bladeName: String {
        get { self[BladeKey.self] }
        set { self[BladeKey.self] = newValue }
    }
}
