import AVFoundation
import SwiftUI

/// The opening crawl, shown once after the first plan is created.
struct CrawlView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var stage = 0          // 0 intro line, 1 logo, 2 crawl
    @State private var offset: CGFloat = 0

    private var origin: String {
        switch app.user?.profile.ability ?? .returning {
        case .couch: return "Never having run more than a few steps, an unlikely hero"
        case .returning: return "After years away from the trails, a returning runner"
        case .base: return "Armed with a modest base and a big dream, a determined runner"
        case .trained: return "Already battle-hardened by many kilometres, a seasoned runner"
        }
    }

    var body: some View {
        let name = (app.user?.displayName ?? "Courier").uppercased()
        let weeks = app.dashboard?.plan?.weeks ?? 0
        let raceDate = app.dashboard?.plan?.raceDate ?? app.user?.profile.raceDate ?? Fmt.isoDate(Date())
        let race = app.dashboard?.plan?.raceName ?? app.user?.profile.raceName ?? "the marathon"
        GeometryReader { g in
            ZStack {
                Color.black.ignoresSafeArea()
                Starfield(density: 220, speed: 0.3).ignoresSafeArea()
                switch stage {
                case 0:
                    Text("A short time ago, on a couch not so far away….")
                        .font(AppFont.body(20, .medium))
                        .foregroundStyle(Color(hex: "#4bd5ee"))
                        .multilineTextAlignment(.center)
                        .padding(40)
                        .transition(.opacity)
                case 1:
                    Text("REBEL\nRUN")
                        .font(AppFont.display(84, .heavy))
                        .multilineTextAlignment(.center)
                        .foregroundStyle(Theme.gold)
                        .shadow(color: Theme.gold.opacity(0.6), radius: 20)
                        .scaleEffect(reduceMotion ? 1 : 0.6)
                        .transition(.asymmetric(insertion: .scale(scale: 2.5).combined(with: .opacity), removal: .opacity))
                default:
                    if reduceMotion {
                        ScrollView {
                            crawlText(name: name, weeks: weeks, raceDate: raceDate, race: race)
                                .frame(width: min(g.size.width - 40, 420))
                                .padding(.vertical, 80)
                        }
                    } else {
                        ZStack(alignment: .top) {
                            Color.clear
                            crawlText(name: name, weeks: weeks, raceDate: raceDate, race: race)
                                .frame(width: min(g.size.width - 48, 400))
                                .fixedSize(horizontal: false, vertical: true)
                                .offset(y: offset)
                        }
                        .frame(width: g.size.width, height: g.size.height)
                        .clipped()
                        .rotation3DEffect(.degrees(32), axis: (x: 1, y: 0, z: 0), anchor: .bottom, perspective: 0.55)
                        .mask(LinearGradient(colors: [.clear, .black.opacity(0.9), .black], startPoint: .top, endPoint: UnitPoint(x: 0.5, y: 0.45)))
                        .onAppear {
                            offset = g.size.height * 0.85
                            withAnimation(.linear(duration: 48)) { offset = -g.size.height * 2.2 }
                        }
                    }
                }
                VStack {
                    HStack {
                        Spacer()
                        Button("Skip") { finish() }
                            .font(AppFont.display(15)).foregroundStyle(Theme.text)
                            .padding(.horizontal, 16).padding(.vertical, 8)
                            .background(Capsule().fill(Color.white.opacity(0.1)))
                    }
                    Spacer()
                }
                .padding()
            }
        }
        .task {
            if reduceMotion { stage = 2; return }
            try? await Task.sleep(for: .seconds(3.2))
            withAnimation(.easeInOut(duration: 0.8)) { stage = 1 }
            try? await Task.sleep(for: .seconds(4))
            withAnimation(.easeInOut(duration: 0.8)) { stage = 2 }
            try? await Task.sleep(for: .seconds(46))
            finish()
        }
    }

    private func crawlText(name: String, weeks: Int, raceDate: String, race: String) -> some View {
        VStack(spacing: 22) {
            Text("Episode I").font(AppFont.display(22, .semibold))
            Text("THE RETURN OF THE RUNNER").font(AppFont.display(32, .heavy)).multilineTextAlignment(.center)
            Group {
                Text("The galaxy lies frozen under the DOMINION OF STILLNESS. From his throne on Aurelia Prime, REGENT VANE has jammed every transmission, so that no world can speak to another.")
                Text("But the REBELLION has found a way: its messages travel on foot, carried by couriers who refuse to stand still. \(origin) — \(name) — has answered Commander Vela Tor's call.")
                Text("With the loyal droid BX-42, our courier must cross \(weeks) weeks of Dominion space — the dunes of Dunerra, the ice of Glacivar, the forests of Verdalis, the fires of Pyrrhos and the clouds of Nimbara — to deliver the final message on \(Fmt.longDate(raceDate)): \(race), all 42.195 kilometres of it….")
            }
            .font(AppFont.body(21, .semibold))
            .multilineTextAlignment(.center)
            .lineSpacing(4)
        }
        .foregroundStyle(Theme.gold)
    }

    private func finish() {
        guard app.showCrawl else { return }
        Task { try? await app.updateProfile(["intro_seen": true]) }
        app.showCrawl = false
        dismiss()
    }
}

/// An incoming story transmission: the ally speaks, then the Dominion boss cuts in.
struct TransmissionView: View {
    var event: StoryEvent
    var onAcknowledge: () -> Void
    @State private var showIntercept = false
    @State private var appeared = false
    @State private var voice = VoiceCrew()

    var body: some View {
        ZStack {
            Color.black.opacity(0.72).ignoresSafeArea()
            VStack(alignment: .leading, spacing: 16) {
                HStack(spacing: 8) {
                    Circle().fill(Theme.danger).frame(width: 8, height: 8).opacity(appeared ? 1 : 0.2)
                        .animation(.easeInOut(duration: 0.7).repeatForever(), value: appeared)
                    Kicker(event.kicker, color: Theme.gold)
                }
                HStack(spacing: 14) {
                    PortraitView(code: event.speaker.code, size: 72)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(event.speaker.name).font(AppFont.display(20)).foregroundStyle(Theme.text)
                        Text(event.speaker.role).font(AppFont.body(14)).foregroundStyle(Theme.textDim)
                    }
                }
                Text(event.text).font(AppFont.body(17)).foregroundStyle(Theme.text).lineSpacing(3)
                    .fixedSize(horizontal: false, vertical: true)
                if let i = event.intercept, showIntercept {
                    HStack(alignment: .top, spacing: 12) {
                        PortraitView(code: i.speaker.code, size: 48)
                        VStack(alignment: .leading, spacing: 4) {
                            Kicker("Dominion intercept · \(i.speaker.name)", color: Theme.danger)
                            Text("“\(i.text)”").font(AppFont.body(15).italic()).foregroundStyle(Theme.text)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    .holo(padding: 12, tint: Theme.danger)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
                }
                Button("Acknowledge") {
                    voice.stop()
                    onAcknowledge()
                }
                .buttonStyle(.blade)
            }
            .holo(hud: true, padding: 20)
            .padding(Theme.gutter)
            .scaleEffect(appeared ? 1 : 0.92)
            .opacity(appeared ? 1 : 0)
        }
        .task(id: event.code) {
            showIntercept = false
            withAnimation(.spring(response: 0.45, dampingFraction: 0.8)) { appeared = true }
            UINotificationFeedbackGenerator().notificationOccurred(.warning)
            if VoiceCrew.storyVoiceEnabled { voice.say(event.text, as: event.speaker) }
            try? await Task.sleep(for: .seconds(2.5))
            withAnimation(.spring(response: 0.5, dampingFraction: 0.85)) { showIntercept = true }
        }
        .onDisappear { voice.stop() }
        .accessibilityAddTraits(.isModal)
    }
}

/// Hyperspace jump after the plan is created.
struct HyperspaceView: View {
    var onDone: () -> Void
    @Environment(\.bladeName) private var blade
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var start = Date()

    var body: some View {
        TimelineView(.animation) { ctx in
            let t = ctx.date.timeIntervalSince(start)
            Canvas { gc, size in
                gc.fill(Path(CGRect(origin: .zero, size: size)), with: .color(.black))
                let c = CGPoint(x: size.width / 2, y: size.height / 2)
                var gen = SeededGenerator(seed: 7)
                let stretch = min(1, t / 1.6)
                for _ in 0..<260 {
                    let a = Double.random(in: 0...(2 * .pi), using: &gen)
                    let r0 = Double.random(in: 10...Double(max(20, size.width * 0.6)), using: &gen)
                    let speed = Double.random(in: 0.6...1.4, using: &gen)
                    let r1 = r0 * (1 + stretch * 3 * speed)
                    let len = (r1 - r0) + 2
                    let cx = Double(c.x), cy = Double(c.y), ca = Foundation.cos(a), sa = Foundation.sin(a)
                    let p1 = CGPoint(x: cx + ca * r1, y: cy + sa * r1)
                    let p0 = CGPoint(x: cx + ca * (r1 - len), y: cy + sa * (r1 - len))
                    var path = Path()
                    path.move(to: p0)
                    path.addLine(to: p1)
                    gc.stroke(path, with: .color(.white.opacity(0.5 + 0.5 * stretch)), lineWidth: 1.2)
                }
                if t > 1.8 {
                    gc.fill(Path(CGRect(origin: .zero, size: size)), with: .color(Theme.blade(blade).opacity(min(1, (t - 1.8) / 0.5))))
                }
            }
        }
        .ignoresSafeArea()
        .task {
            UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
            try? await Task.sleep(for: .seconds(reduceMotion ? 0.4 : 2.4))
            onDone()
        }
    }
}
