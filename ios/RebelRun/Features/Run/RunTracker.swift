import CoreLocation
import Foundation

struct TrackPoint: Codable, Hashable {
    var lat: Double
    var lon: Double
    var t: Int          // ms since run start
    var alt: Double?

    // Compact array encoding: [lat, lon, t, alt?]
    init(lat: Double, lon: Double, t: Int, alt: Double? = nil) { self.lat = lat; self.lon = lon; self.t = t; self.alt = alt }
    init(from decoder: Decoder) throws {
        var c = try decoder.unkeyedContainer()
        lat = try c.decode(Double.self); lon = try c.decode(Double.self); t = try c.decode(Int.self)
        if c.isAtEnd {
            alt = nil
        } else if try c.decodeNil() {
            alt = nil
        } else {
            alt = try c.decode(Double.self)
        }
    }
    func encode(to encoder: Encoder) throws {
        var c = encoder.unkeyedContainer()
        try c.encode(lat); try c.encode(lon); try c.encode(t)
        if let alt { try c.encode((alt * 10).rounded() / 10) }
    }
}

enum TrackerState: String, Codable { case idle, running, paused, finished }

struct TrackerSnapshot: Codable, Equatable {
    var version = 1
    var clientId = UUID().uuidString.lowercased()
    var mission: Mission?
    var startedAt: Date?
    var state: TrackerState = .idle
    var segments: [[TrackPoint]] = [[]]
    var distanceM: Double = 0
    var pausedSec: Double = 0
    var pauseStartedAt: Date?
    var finishedAt: Date?
    var gpsEnabled = true
}

/// Persists the in-progress run so it survives the app being killed or the phone restarting.
enum TrackerStore {
    private static var url: URL {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("run-checkpoint.json")
    }

    static func save(_ s: TrackerSnapshot) {
        guard let data = try? JSONEncoder().encode(s) else { return }
        try? data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    static func load() -> TrackerSnapshot? {
        guard let data = try? Data(contentsOf: url), let s = try? JSONDecoder().decode(TrackerSnapshot.self, from: data),
              s.state != .idle else { return nil }
        // Ignore stale checkpoints (more than two days old).
        if let start = s.startedAt, Date().timeIntervalSince(start) > 48 * 3600 { clear(); return nil }
        return s
    }

    static func clear() { try? FileManager.default.removeItem(at: url) }
}

/// GPS run tracker.
/// - Wall-clock timing (robust against the app being suspended).
/// - Each pause starts a new segment so distance is never counted while paused.
/// - Filters inaccurate fixes, sub-accuracy jitter and impossible speed spikes.
@Observable
final class RunTracker {
    enum GPS: Equatable { case off, searching, weak(Int), good(Int), denied, unavailable }

    static let maxAccuracy: Double = 30
    static let maxSpeed: Double = 9          // m/s, ~32 km/h — far beyond running speed
    static let maxPoints = 28_000

    private(set) var snap = TrackerSnapshot()
    private(set) var gps: GPS = .off
    /// Most recent filtered location (for the live map).
    private(set) var lastLocation: CLLocation?
    var onCheckpoint: ((TrackerSnapshot) -> Void)?

    private let manager = CLLocationManager()
    private let proxy = LocationProxy()
    private var backgroundSession: CLBackgroundActivitySession?

    init() {
        manager.delegate = proxy
        manager.activityType = .fitness
        manager.desiredAccuracy = kCLLocationAccuracyBest
        manager.distanceFilter = kCLDistanceFilterNone
        manager.pausesLocationUpdatesAutomatically = false
        proxy.onLocations = { [weak self] in self?.handle($0) }
        proxy.onAuthorization = { [weak self] in self?.authorizationChanged() }
        proxy.onError = { [weak self] err in
            if (err as? CLError)?.code == .denied { self?.gps = .denied }
        }
    }

    var authorization: CLAuthorizationStatus { manager.authorizationStatus }

    /// Start GPS before the run so the first fix is ready at the start line.
    func warmUp() {
        guard snap.gpsEnabled else { return }
        switch manager.authorizationStatus {
        case .notDetermined:
            gps = .searching
            manager.requestWhenInUseAuthorization()
        case .denied, .restricted:
            gps = .denied
        default:
            startUpdates()
        }
    }

    private func authorizationChanged() {
        switch manager.authorizationStatus {
        case .authorizedWhenInUse, .authorizedAlways: if (snap.gpsEnabled && gps != .off) || snap.state == .running { startUpdates() }
        case .denied, .restricted: gps = .denied
        default: break
        }
    }

    private func startUpdates() {
        if case .good = gps {} else if case .weak = gps {} else { gps = .searching }
        manager.allowsBackgroundLocationUpdates = true
        manager.showsBackgroundLocationIndicator = true
        if backgroundSession == nil { backgroundSession = CLBackgroundActivitySession() }
        manager.startUpdatingLocation()
    }

    func stopGPS() {
        manager.stopUpdatingLocation()
        manager.allowsBackgroundLocationUpdates = false
        backgroundSession?.invalidate()
        backgroundSession = nil
        gps = .off
    }

    func setGPSEnabled(_ on: Bool) {
        snap.gpsEnabled = on
        if on { warmUp() } else { stopGPS() }
    }

    func start(mission: Mission?, now: Date = Date()) {
        let gpsOn = snap.gpsEnabled
        snap = TrackerSnapshot(mission: mission, startedAt: now, state: .running, gpsEnabled: gpsOn)
        if gpsOn { warmUp() }
        checkpoint()
    }

    /// Resume a checkpointed run after the app was relaunched.
    func restore(_ s: TrackerSnapshot) {
        snap = s
        if snap.state == .running { snap.segments.append([]) }
        if snap.state != .finished && snap.gpsEnabled { warmUp() }
    }

    func pause(now: Date = Date()) {
        guard snap.state == .running else { return }
        snap.state = .paused
        snap.pauseStartedAt = now
        checkpoint()
    }

    func resume(now: Date = Date()) {
        guard snap.state == .paused else { return }
        snap.pausedSec += now.timeIntervalSince(snap.pauseStartedAt ?? now)
        snap.pauseStartedAt = nil
        snap.segments.append([])
        snap.state = .running
        checkpoint()
    }

    func finish(now: Date = Date()) {
        if snap.state == .paused {
            snap.pausedSec += now.timeIntervalSince(snap.pauseStartedAt ?? now)
            snap.pauseStartedAt = nil
        }
        snap.state = .finished
        snap.finishedAt = now
        stopGPS()
        checkpoint()
    }

    func discard() {
        stopGPS()
        snap = TrackerSnapshot()
        TrackerStore.clear()
    }

    func checkpoint() {
        TrackerStore.save(snap)
        onCheckpoint?(snap)
    }

    // MARK: derived values

    func movingSec(now: Date = Date()) -> Double {
        guard let start = snap.startedAt, snap.state != .idle else { return 0 }
        let end = snap.finishedAt ?? now
        let pausedNow = snap.state == .paused ? now.timeIntervalSince(snap.pauseStartedAt ?? now) : 0
        return max(0, end.timeIntervalSince(start) - snap.pausedSec - pausedNow)
    }

    func elapsedSec(now: Date = Date()) -> Double {
        guard let start = snap.startedAt, snap.state != .idle else { return 0 }
        return max(0, (snap.finishedAt ?? now).timeIntervalSince(start))
    }

    var distanceKm: Double { snap.distanceM / 1000 }

    var pointCount: Int { snap.segments.reduce(0) { $0 + $1.count } }

    /// Rolling pace (sec/km) over roughly the last 30 seconds of the current segment.
    var currentPace: Double? { Self.rollingPace(snap.segments.last ?? []) }

    static func rollingPace(_ seg: [TrackPoint]) -> Double? {
        guard seg.count >= 2, let last = seg.last else { return nil }
        var d = 0.0
        var i = seg.count - 1
        while i > 0 && last.t - seg[i - 1].t <= 30_000 {
            d += Geo.haversine(seg[i - 1].lat, seg[i - 1].lon, seg[i].lat, seg[i].lon)
            i -= 1
        }
        let dt = Double(last.t - seg[i].t) / 1000
        guard dt >= 8, d >= 10 else { return nil }
        return dt / (d / 1000)
    }

    var averagePace: Double? {
        let km = distanceKm
        guard km > 0.05 else { return nil }
        return movingSec() / km
    }

    /// Segments in the API's format: [[lat, lon, ms]].
    var apiSegments: [[[Double]]] {
        snap.segments.filter { !$0.isEmpty }.map { $0.map { [$0.lat, $0.lon, Double($0.t)] } }
    }

    /// Locations for the Apple Health workout route.
    var locations: [CLLocation] {
        guard let start = snap.startedAt else { return [] }
        return snap.segments.flatMap { $0 }.map {
            CLLocation(coordinate: CLLocationCoordinate2D(latitude: $0.lat, longitude: $0.lon), altitude: $0.alt ?? 0,
                       horizontalAccuracy: 5, verticalAccuracy: $0.alt == nil ? -1 : 10,
                       timestamp: start.addingTimeInterval(Double($0.t) / 1000))
        }
    }

    // MARK: filtering

    /// Pure filter step, exposed for unit tests: returns the distance to add, or nil to drop the fix.
    static func accept(prev: TrackPoint?, lat: Double, lon: Double, t: Int, accuracy: Double) -> Double? {
        guard accuracy >= 0, accuracy <= maxAccuracy else { return nil }
        guard let prev else { return 0 }
        let d = Geo.haversine(prev.lat, prev.lon, lat, lon)
        let dt = Double(t - prev.t) / 1000
        if dt <= 0 || d < max(3, accuracy * 0.4) { return nil }
        if d / dt > maxSpeed { return nil }
        return d
    }

    private func handle(_ locations: [CLLocation]) {
        for loc in locations {
            let acc = loc.horizontalAccuracy
            gps = acc >= 0 && acc <= Self.maxAccuracy ? .good(Int(acc.rounded())) : .weak(Int(max(0, acc).rounded()))
            guard snap.state == .running, let start = snap.startedAt, pointCount < Self.maxPoints,
                  loc.timestamp >= start.addingTimeInterval(-2) else { continue }
            // Ignore cached fixes older than a few seconds.
            if Date().timeIntervalSince(loc.timestamp) > 10 { continue }
            let t = max(0, Int(loc.timestamp.timeIntervalSince(start) * 1000))
            let prev = snap.segments[snap.segments.count - 1].last
            guard let add = Self.accept(prev: prev, lat: loc.coordinate.latitude, lon: loc.coordinate.longitude, t: t, accuracy: acc) else { continue }
            snap.distanceM += add
            snap.segments[snap.segments.count - 1].append(TrackPoint(
                lat: loc.coordinate.latitude, lon: loc.coordinate.longitude, t: t,
                alt: loc.verticalAccuracy >= 0 ? loc.altitude : nil))
            lastLocation = loc
        }
    }
}

private final class LocationProxy: NSObject, CLLocationManagerDelegate {
    var onLocations: (([CLLocation]) -> Void)?
    var onAuthorization: (() -> Void)?
    var onError: ((Error) -> Void)?

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) { onLocations?(locations) }
    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) { onAuthorization?() }
    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) { onError?(error) }
}
