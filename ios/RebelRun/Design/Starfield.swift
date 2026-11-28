import SwiftUI

/// Slowly drifting starfield with a soft nebula glow. Respects Reduce Motion.
struct Starfield: View {
    var density: Int = 140
    var speed: Double = 1
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.bladeName) private var blade

    private struct Star { var x: Double; var y: Double; var z: Double; var twinkle: Double }

    private static func makeStars(_ n: Int) -> [Star] {
        var gen = SeededGenerator(seed: 42)
        return (0..<n).map { _ in
            Star(x: .random(in: 0...1, using: &gen), y: .random(in: 0...1, using: &gen),
                 z: .random(in: 0.15...1, using: &gen), twinkle: .random(in: 0...(2 * .pi), using: &gen))
        }
    }

    @State private var stars: [Star] = []

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: reduceMotion)) { ctx in
            Canvas { gc, size in
                let t = ctx.date.timeIntervalSinceReferenceDate
                // nebula
                let accent = Theme.blade(blade)
                gc.fill(Path(ellipseIn: CGRect(x: -size.width * 0.3, y: -size.height * 0.1, width: size.width * 1.2, height: size.height * 0.6)),
                        with: .radialGradient(Gradient(colors: [accent.opacity(0.10), .clear]),
                                              center: CGPoint(x: size.width * 0.3, y: size.height * 0.15), startRadius: 0, endRadius: size.width * 0.8))
                gc.fill(Path(ellipseIn: CGRect(x: size.width * 0.2, y: size.height * 0.5, width: size.width, height: size.height * 0.6)),
                        with: .radialGradient(Gradient(colors: [Theme.violet.opacity(0.08), .clear]),
                                              center: CGPoint(x: size.width * 0.8, y: size.height * 0.8), startRadius: 0, endRadius: size.width * 0.7))
                for s in stars {
                    let drift = reduceMotion ? 0 : (t * 0.004 * speed * s.z).truncatingRemainder(dividingBy: 1)
                    var y = s.y + drift
                    if y > 1 { y -= 1 }
                    let r = 0.4 + s.z * 1.3
                    let alpha = 0.35 + 0.55 * s.z * (0.75 + 0.25 * sin(t * 1.3 + s.twinkle))
                    let w = Double(size.width), h = Double(size.height)
                    gc.fill(Path(ellipseIn: CGRect(x: s.x * w, y: y * h, width: r, height: r)),
                            with: .color(.white.opacity(alpha)))
                }
            }
        }
        .onAppear { if stars.isEmpty { stars = Self.makeStars(density) } }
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
