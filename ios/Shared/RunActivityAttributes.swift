import ActivityKit
import Foundation

/// Live Activity shown on the Lock Screen and Dynamic Island while a run is in progress.
struct RunActivityAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        /// Start of the moving clock (run start + total paused time), so the widget can count up by itself.
        var clockStart: Date
        /// When paused, the frozen moving time in seconds.
        var pausedSeconds: Double?
        var distanceText: String
        var unitText: String
        var paceText: String
        var phase: String?
        var phaseEndsAt: Date?
    }

    var missionTitle: String
    var bladeHex: String
}
