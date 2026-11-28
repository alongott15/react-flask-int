import ActivityKit
import Foundation
import UIKit

/// Drives a run: tracker, interval cues, voice crew, haptics, Live Activity and music.
@MainActor
@Observable
final class RunController {
    let tracker = RunTracker()
    let mission: Mission?
    let timeline: [IntervalPhase]
    let units: Units
    let userName: String
    let blade: String

    private(set) var phaseIndex = -1
    private(set) var crewLine: (code: String, text: String)?
    var spotify: SpotifyStatus?
    private(set) var nowPlaying: NowPlaying?
    private(set) var voiceOn = VoiceCrew.enabled

    func setVoice(_ on: Bool) {
        voiceOn = on
        VoiceCrew.enabled = on
        if !on { voice.stop() }
    }

    private let voice = VoiceCrew()
    private var timer: Timer?
    private var lastSplit = 0
    private var tauntsDone: Set<Int> = []
    private var targetDone = false
    private var activity: Activity<RunActivityAttributes>?
    private var lastActivityUpdate = Date.distantPast
    private var lastCheckpoint = Date()
    private var nowPlayingTask: Task<Void, Never>?

    init(mission: Mission?, units: Units, userName: String, blade: String) {
        self.mission = mission
        self.units = units
        self.userName = userName
        self.blade = blade
        timeline = Intervals.timeline(mission?.structure)
    }

    var ally: Character? { mission.flatMap { Crew.ally(of: $0.planet) } ?? Crew.get("bx42") }
    var boss: Character? {
        guard let m = mission, m.isBoss else { return nil }
        return Crew.boss(of: m.planet)
    }
    var droid: Character? { Crew.get("bx42") }
    var slot: SoundtrackSlot { SoundtrackSlot.forKind(mission?.kind) }
    var splitMetres: Double { units == .mi ? 1609.344 : 1000 }

    var currentPhase: (index: Int, phase: IntervalPhase, remaining: Double?)? {
        Intervals.phase(at: tracker.movingSec(), in: timeline)
    }

    /// Fraction of the mission's target done (distance or duration), if it has one.
    var targetProgress: Double? {
        guard let m = mission else { return nil }
        if m.phase != "foundation", let km = m.targetDistanceKm, km > 0 { return tracker.distanceKm / km }
        if let sec = m.targetDurationSec, sec > 0 { return tracker.movingSec() / Double(sec) }
        if let km = m.targetDistanceKm, km > 0 { return tracker.distanceKm / km }
        return nil
    }

    // MARK: lifecycle

    func prepare() {
        tracker.warmUp()
        Task { spotify = try? await APIClient.shared.get("/spotify/status") }
    }

    func start() {
        tracker.start(mission: mission)
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        if let boss, let intro = boss.intro {
            say(Crew.fill(intro, name: userName), as: boss)
        } else if let ally, let line = Crew.pick(ally.start, seed: Int(Date().timeIntervalSince1970)) {
            say(Crew.fill(line, name: userName), as: ally)
        } else {
            say("Mission started. Good luck, courier.", as: droid)
        }
        if let first = timeline.first {
            phaseIndex = 0
            say(Intervals.cue(first), as: droid, delay: true)
        }
        startTimer()
        startLiveActivity()
        autoplayMusic()
        startNowPlaying()
    }

    func restore(_ snap: TrackerSnapshot) {
        tracker.restore(snap)
        lastSplit = Int(tracker.snap.distanceM / splitMetres)
        if let p = currentPhase { phaseIndex = p.index }
        targetDone = (targetProgress ?? 0) >= 1
        if snap.state != .finished {
            startTimer()
            startLiveActivity()
            startNowPlaying()
        }
    }

    func pause() {
        tracker.pause()
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        say("Paused.", as: droid, interrupt: true)
        updateActivity(force: true)
    }

    func resume() {
        tracker.resume()
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        say("Resuming. Let's go.", as: droid, interrupt: true)
        updateActivity(force: true)
    }

    func finish() {
        tracker.finish()
        timer?.invalidate()
        timer = nil
        nowPlayingTask?.cancel()
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        if let boss, (targetProgress ?? 0) >= 0.9, let line = Crew.pick(boss.defeat, seed: lastSplit) {
            say(line, as: boss, interrupt: true)
        } else {
            say("Run complete. \(spokenDistance(tracker.snap.distanceM)) in \(spokenTime(tracker.movingSec())).", as: droid, interrupt: true)
        }
        endLiveActivity()
    }

    func discard() {
        timer?.invalidate()
        timer = nil
        nowPlayingTask?.cancel()
        voice.stop()
        tracker.discard()
        endLiveActivity()
    }

    func teardown() {
        timer?.invalidate()
        nowPlayingTask?.cancel()
    }

    // MARK: ticking

    private func startTimer() {
        timer?.invalidate()
        let t = Timer(timeInterval: 1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick() }
        }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    private func tick() {
        guard tracker.snap.state == .running else { return }
        let now = Date()

        // Interval phase changes
        if let p = currentPhase, p.index != phaseIndex {
            phaseIndex = p.index
            let fast = ["run", "fast", "hill"].contains(p.phase.kind)
            UINotificationFeedbackGenerator().notificationOccurred(fast ? .warning : .success)
            say(Intervals.cue(p.phase), as: droid, interrupt: true)
            updateActivity(force: true)
        } else if let p = currentPhase, let rem = p.remaining, rem <= 3.5, rem > 2.5 {
            UIImpactFeedbackGenerator(style: .light).impactOccurred()
        }

        // Kilometre / mile splits
        let split = Int(tracker.snap.distanceM / splitMetres)
        if split > lastSplit {
            lastSplit = split
            UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
            var line = "\(units == .mi ? "Mile" : "Kilometre") \(split). Pace \(spokenPace(tracker.averagePace))."
            if let ally, let extra = Crew.pick(ally.km, seed: split) { line += " " + Crew.fill(extra, name: userName) }
            say(line, as: ally)
        }

        // Boss taunts at 25 / 50 / 75 %
        if let boss, let prog = targetProgress {
            for (i, mark) in [0.25, 0.5, 0.75].enumerated() where prog >= mark && !tauntsDone.contains(i) {
                tauntsDone.insert(i)
                if i < boss.taunts.count { say(boss.taunts[i], as: boss) }
            }
        }

        // Target reached
        if !targetDone, let prog = targetProgress, prog >= 1 {
            targetDone = true
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            if let ally, let line = Crew.pick(ally.target, seed: 0) { say(Crew.fill(line, name: userName), as: ally) }
            else { say("Target reached. Mission objective complete.", as: droid) }
        }

        if now.timeIntervalSince(lastCheckpoint) >= 10 {
            lastCheckpoint = now
            tracker.checkpoint()
        }
        updateActivity()
    }

    private func say(_ text: String, as character: Character?, interrupt: Bool = false, delay: Bool = false) {
        crewLine = (character?.code ?? "bx42", text)
        guard voiceOn else { return }
        if delay {
            Task { try? await Task.sleep(for: .seconds(4)); voice.say(text, as: character) }
        } else {
            voice.say(text, as: character, interrupt: interrupt)
        }
    }

    private func spokenPace(_ secPerKm: Double?) -> String {
        guard let s = secPerKm, s.isFinite, s > 0, s < 3600 else { return "unknown" }
        let v = Int((units == .mi ? s * Fmt.kmPerMile : s).rounded())
        return "\(v / 60) \(v % 60 == 0 ? "flat" : String(format: "%02d", v % 60))"
    }

    private func spokenDistance(_ m: Double) -> String {
        let v = units == .mi ? m / 1609.344 : m / 1000
        return String(format: "%.2f %@", v, units == .mi ? "miles" : "kilometres")
    }

    private func spokenTime(_ sec: Double) -> String {
        let s = Int(sec), h = s / 3600, m = (s % 3600) / 60
        return h > 0 ? "\(h) hours \(m) minutes" : "\(m) minutes"
    }

    // MARK: Live Activity

    private func activityState() -> RunActivityAttributes.ContentState {
        let snap = tracker.snap
        let start = (snap.startedAt ?? Date()).addingTimeInterval(snap.pausedSec)
        let phase = currentPhase
        return .init(
            clockStart: start,
            pausedSeconds: snap.state == .paused ? tracker.movingSec() : nil,
            distanceText: Fmt.dist(tracker.distanceKm, units, digits: 2),
            unitText: Fmt.unit(units),
            paceText: Fmt.pace(tracker.currentPace ?? tracker.averagePace, units) + Fmt.paceUnit(units),
            phase: phase.map { $0.phase.label },
            phaseEndsAt: phase?.remaining.map { Date().addingTimeInterval($0) }
        )
    }

    private func startLiveActivity() {
        guard ActivityAuthorizationInfo().areActivitiesEnabled, activity == nil else { return }
        let attrs = RunActivityAttributes(missionTitle: mission?.title ?? "Free run", bladeHex: bladeHex)
        activity = try? Activity.request(attributes: attrs, content: .init(state: activityState(), staleDate: nil), pushType: nil)
    }

    private func updateActivity(force: Bool = false) {
        guard let activity else { return }
        let now = Date()
        guard force || now.timeIntervalSince(lastActivityUpdate) >= 5 else { return }
        lastActivityUpdate = now
        let state = activityState()
        Task { await activity.update(.init(state: state, staleDate: nil)) }
    }

    private func endLiveActivity() {
        guard let activity else { return }
        let state = activityState()
        self.activity = nil
        Task { await activity.end(.init(state: state, staleDate: nil), dismissalPolicy: .after(Date().addingTimeInterval(60))) }
    }

    private var bladeHex: String {
        ["emerald": "#4dff9a", "violet": "#b98bff", "amber": "#ffc94d", "crimson": "#ff4d64",
         "solar": "#ffe9a8", "nebula": "#ff5fd2", "frost": "#d6f3ff"][blade] ?? "#49e6ff"
    }

    // MARK: music

    var musicReady: Bool { spotify?.connected == true }

    private func autoplayMusic() {
        Task {
            if spotify == nil { spotify = try? await APIClient.shared.get("/spotify/status") }
            guard let s = spotify, s.connected, s.settings.autoplay, s.settings[slot] != nil else { return }
            if s.premium {
                _ = try? await SpotifyAPI.play(slot)
            }
        }
    }

    func playPowerSong() async {
        do {
            _ = try await SpotifyAPI.play(.power)
            say("Power song engaged!", as: droid)
        } catch {
            if let item = spotify?.settings.power { await UIApplication.shared.open(item.openURL) }
        }
    }

    func control(_ action: String) async {
        try? await SpotifyAPI.control(action)
        try? await Task.sleep(for: .milliseconds(600))
        nowPlaying = try? await SpotifyAPI.now()
    }

    private func startNowPlaying() {
        nowPlayingTask?.cancel()
        nowPlayingTask = Task { [weak self] in
            while !Task.isCancelled {
                if self?.musicReady == true, UIApplication.shared.applicationState == .active {
                    let np = try? await SpotifyAPI.now()
                    self?.nowPlaying = np
                }
                try? await Task.sleep(for: .seconds(15))
            }
        }
    }
}
