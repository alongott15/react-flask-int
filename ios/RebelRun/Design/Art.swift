import SwiftUI

/// Character portrait (rendered art in the asset catalog). Unmet characters show as a silhouette.
struct PortraitView: View {
    var code: String
    var known: Bool = true
    var size: CGFloat = 64
    var ring: Color? = nil

    var body: some View {
        let accent = ring ?? Crew.get(code).map { Color(hex: $0.accent) } ?? Theme.lineStrong
        Image(known ? "portrait_\(code)" : "portrait_\(code)_unknown")
            .resizable()
            .interpolation(.high)
            .scaledToFill()
            .frame(width: size, height: size)
            .clipShape(Circle())
            .overlay(Circle().strokeBorder(accent.opacity(known ? 0.9 : 0.3), lineWidth: max(1.5, size / 36)))
            .shadow(color: accent.opacity(known ? 0.45 : 0), radius: size / 8)
            .accessibilityLabel(known ? (Crew.get(code)?.name ?? code) : "Unknown contact")
    }
}

struct PlanetView: View {
    var code: String
    var size: CGFloat = 80
    var dimmed = false
    var body: some View {
        Image("planet_\(code)")
            .resizable()
            .interpolation(.high)
            .scaledToFit()
            .frame(width: size, height: size)
            .saturation(dimmed ? 0.1 : 1)
            .opacity(dimmed ? 0.55 : 1)
            .accessibilityHidden(true)
    }
}

/// BX-42 with the equipped skin; bobs gently unless Reduce Motion is on.
struct DroidView: View {
    var skin: String = "classic"
    var size: CGFloat = 64
    var animated = true
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var up = false

    var body: some View {
        Image("droid_\(skin)")
            .resizable()
            .interpolation(.high)
            .scaledToFit()
            .frame(width: size, height: size)
            .offset(y: up ? -3 : 3)
            .onAppear {
                guard animated, !reduceMotion else { return }
                withAnimation(.easeInOut(duration: 1.8).repeatForever(autoreverses: true)) { up = true }
            }
            .accessibilityLabel("BX-42")
    }
}

struct ShipView: View {
    var hull: String
    var paint: String
    var engine: String
    var width: CGFloat = 220
    var body: some View {
        Image("ship_\(hull)_\(paint)_\(engine)")
            .resizable()
            .interpolation(.high)
            .scaledToFit()
            .frame(width: width)
            .accessibilityLabel("Your ship")
    }
}

/// Rank emblem: a chevron stack inside a hexagon.
struct RankEmblem: View {
    var index: Int
    var size: CGFloat = 52
    @Environment(\.bladeName) private var blade

    var body: some View {
        let accent = index >= 8 ? Theme.gold : Theme.blade(blade)
        ZStack {
            Hexagon().fill(accent.opacity(0.14))
            Hexagon().stroke(accent, lineWidth: 2).shadow(color: accent.opacity(0.7), radius: 5)
            VStack(spacing: -size * 0.12) {
                ForEach(0..<min(3, index / 3 + 1), id: \.self) { _ in
                    Image(systemName: "chevron.up").font(.system(size: size * 0.28, weight: .black))
                }
            }
            .foregroundStyle(accent)
            if index % 3 > 0 {
                HStack(spacing: 2) {
                    ForEach(0..<(index % 3), id: \.self) { _ in Circle().frame(width: size * 0.07, height: size * 0.07) }
                }
                .foregroundStyle(accent)
                .offset(y: size * 0.32)
            }
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }
}

struct Hexagon: Shape {
    func path(in r: CGRect) -> Path {
        var p = Path()
        let cx = Double(r.midX), cy = Double(r.midY), rad = Double(min(r.width, r.height)) / 2
        for i in 0..<6 {
            let a = Double(i) * Double.pi / 3 - Double.pi / 2
            let pt = CGPoint(x: cx + rad * Foundation.cos(a), y: cy + rad * Foundation.sin(a))
            if i == 0 { p.move(to: pt) } else { p.addLine(to: pt) }
        }
        p.closeSubpath()
        return p
    }
}

/// Achievement badge medallion.
struct BadgeView: View {
    var achievement: Achievement
    var size: CGFloat = 60
    var body: some View {
        let unlocked = achievement.unlockedAt != nil
        let c = Theme.tier(achievement.tier)
        ZStack {
            Circle().fill(unlocked ? c.opacity(0.16) : Color.white.opacity(0.04))
            Circle().strokeBorder(unlocked ? c : Theme.line, lineWidth: 2)
            Image(systemName: Self.symbol(achievement.glyph))
                .font(.system(size: size * 0.38, weight: .semibold))
                .foregroundStyle(unlocked ? c : Theme.textFaint)
        }
        .frame(width: size, height: size)
        .shadow(color: unlocked ? c.opacity(0.5) : .clear, radius: 8)
        .accessibilityHidden(true)
    }

    static func symbol(_ glyph: String) -> String {
        switch glyph {
        case "boot": return "shoeprints.fill"
        case "bolt": return "bolt.fill"
        case "chain": return "link"
        case "crown": return "crown.fill"
        case "galaxy": return "sparkles"
        case "half": return "circle.lefthalf.filled"
        case "heart": return "heart.fill"
        case "map": return "map.fill"
        case "moon": return "moon.stars.fill"
        case "orbit": return "circle.dashed"
        case "planet": return "globe.europe.africa.fill"
        case "return": return "arrow.uturn.backward.circle.fill"
        case "shield": return "shield.fill"
        case "skull": return "flame.fill"
        case "star": return "star.fill"
        case "sunrise": return "sunrise.fill"
        case "wall": return "square.stack.3d.up.fill"
        case "warp": return "hare.fill"
        case "wrench": return "wrench.and.screwdriver.fill"
        default: return "seal.fill"
        }
    }
}

/// Tiny route thumbnail drawn from an encoded polyline.
struct RouteThumb: View {
    var polyline: String
    var color: Color
    var body: some View {
        GeometryReader { g in
            let pts = Geo.project(Geo.decodePolyline(polyline), w: g.size.width, h: g.size.height)
            Path { p in
                guard let first = pts.first else { return }
                p.move(to: first)
                pts.dropFirst().forEach { p.addLine(to: $0) }
            }
            .stroke(color, style: StrokeStyle(lineWidth: 2, lineCap: .round, lineJoin: .round))
            .shadow(color: color.opacity(0.6), radius: 3)
        }
        .accessibilityHidden(true)
    }
}
