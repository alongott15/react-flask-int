import Foundation

/// Interval timeline for structured missions (run/walk, intervals, hills, fartlek).
struct IntervalPhase: Hashable {
    var kind: String
    var label: String
    var start: Double        // seconds of moving time
    var end: Double?         // nil = open-ended
    var rep: Int?
    var reps: Int?
}

enum Intervals {
    static let labels: [String: String] = [
        "run": "Run", "walk": "Walk", "fast": "Push", "jog": "Recover", "easy": "Cruise",
        "hill": "Climb", "warmup": "Warm-up", "cooldown": "Cool-down", "free": "Free flight",
    ]
    static let spoken: [String: String] = [
        "run": "Run", "walk": "Walk", "fast": "Push hard", "jog": "Easy jog", "easy": "Ease off",
        "hill": "Climb", "warmup": "Warm up", "cooldown": "Cool down",
        "free": "Free flight. Keep going as long as the mission needs",
    ]

    static func timeline(_ s: Structure?) -> [IntervalPhase] {
        guard let s, s.type == "intervals", let segs = s.segments, !segs.isEmpty else { return [] }
        var out: [IntervalPhase] = []
        var t = 0.0
        let walkWarmup = segs.contains { $0.kind == "walk" }
        if let w = s.warmupSec, w > 0 {
            out.append(IntervalPhase(kind: "warmup", label: walkWarmup ? "Warm-up walk" : "Warm-up", start: t, end: t + Double(w)))
            t += Double(w)
        }
        let reps = s.reps ?? 1
        for r in 1...max(1, reps) {
            for (i, seg) in segs.enumerated() {
                // Skip the trailing recovery after the last rep.
                if r == reps && i == segs.count - 1 && segs.count > 1 { continue }
                out.append(IntervalPhase(kind: seg.kind, label: labels[seg.kind] ?? seg.kind, start: t, end: t + Double(seg.sec), rep: r, reps: reps))
                t += Double(seg.sec)
            }
        }
        if let c = s.cooldownSec, c > 0 {
            out.append(IntervalPhase(kind: "cooldown", label: walkWarmup ? "Cool-down walk" : "Cool-down", start: t, end: t + Double(c)))
            t += Double(c)
        }
        out.append(IntervalPhase(kind: "free", label: labels["free"]!, start: t, end: nil))
        return out
    }

    static func phase(at t: Double, in timeline: [IntervalPhase]) -> (index: Int, phase: IntervalPhase, remaining: Double?)? {
        guard !timeline.isEmpty else { return nil }
        for (i, p) in timeline.enumerated() {
            if let end = p.end {
                if t < end { return (i, p, end - t) }
            } else {
                return (i, p, nil)
            }
        }
        return (timeline.count - 1, timeline[timeline.count - 1], nil)
    }

    static func spokenDuration(_ sec: Int) -> String {
        if sec < 60 { return "\(sec) seconds" }
        let m = sec / 60, s = sec % 60
        let mm = m == 1 ? "1 minute" : "\(m) minutes"
        return s > 0 ? "\(mm) \(s) seconds" : mm
    }

    static func cue(_ p: IntervalPhase) -> String {
        let base = spoken[p.kind] ?? p.label
        guard let end = p.end else { return base }
        let dur = spokenDuration(Int(end - p.start))
        var rep = ""
        if let r = p.rep, let n = p.reps, n > 1, ["run", "fast", "hill"].contains(p.kind) {
            rep = ". Rep \(r) of \(n)"
        }
        return "\(base) for \(dur)\(rep)"
    }
}
