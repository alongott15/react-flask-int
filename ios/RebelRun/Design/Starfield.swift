import SwiftUI

/// Slowly drifting starfield with a soft nebula glow. Respects Reduce Motion.
struct Starfield: View {
    var density: Int = 140
    var speed: Double = 1
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.bladeName) private var blade

    private struct Star { var x: Double; var y: Double; var z: Double; var twinkle: Double }

    private static let field: [Star] = {
        var gen = SeededGenerator(seed: 42)
        return (0..<260).map { _ in
            Star(x: .random(in: 0...1, using: &gen), y: .random(in: 0...1, using: &gen),
                 z: .random(in: 0.15...1, using: &gen), twinkle: .random(in: 0...(2 * .pi), using: &gen))
        }
    }()

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: reduceMotion)) { ctx in
            Canvas { gc, size in
                let t = ctx.date.timeIntervalSinceReferenceDate
                // nebula glows, faded over the whole canvas so there are no hard edges
                let accent = Theme.blade(blade)
                let all = Path(CGRect(origin: .zero, size: size))
                gc.fill(all, with: .radialGradient(Gradient(colors: [accent.opacity(0.12), accent.opacity(0.04), .clear]),
                                                   center: CGPoint(x: size.width * 0.25, y: size.height * 0.12),
                                                   startRadius: 0, endRadius: size.width * 0.9))
                gc.fill(all, with: .radialGradient(Gradient(colors: [Theme.violet.opacity(0.10), Theme.violet.opacity(0.03), .clear]),
                                                   center: CGPoint(x: size.width * 0.85, y: size.height * 0.82),
                                                   startRadius: 0, endRadius: size.width * 0.85))
                for s in Self.field.prefix(density) {
                    let drift = reduceMotion ? 0 : (t * 0.004 * speed * s.z).truncatingRemainder(dividingBy: 1)
                    var y = s.y + drift
                    if y > 1 { y -= 1 }
                    let r = 0.8 + s.z * 1.6
                    let alpha = 0.3 + 0.65 * s.z * (0.75 + 0.25 * Foundation.sin(t * 1.3 + s.twinkle))
                    let w = Double(size.width), h = Double(size.height)
                    gc.fill(Path(ellipseIn: CGRect(x: s.x * w, y: y * h, width: r, height: r)),
                            with: .color(.white.opacity(alpha)))
                }
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

struct SeededGenerator: RandomNumberGenerator {
    private var state: UInt64
    init(seed: UInt64) { state = seed &+ 0x9E3779B97F4A7C15 }
    mutating func next() -> UInt64 {
        state &+= 0x9E3779B97F4A7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58476D1CE4E5B9
        z = (z ^ (z >> 27)) &* 0x94D049BB133111EB
        return z ^ (z >> 31)
    }
}

/// Full-screen space background used behind every screen.
struct SpaceBackground: View {
    var body: some View {
        ZStack {
            LinearGradient(colors: [Theme.space1, Theme.space0], startPoint: .top, endPoint: .bottom)
            Starfield()
        }
        .ignoresSafeArea()
    }
}
