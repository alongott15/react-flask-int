import XCTest
@testable import RebelRun

/// Decodes JSON captured from the real Flask API (backend/tools/export_ios_fixtures.py).
final class ModelDecodingTests: XCTestCase {
    private func fixture<T: Decodable>(_ name: String, as: T.Type = T.self) throws -> T {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: name, withExtension: "json"), "missing fixture \(name)")
        return try APIClient.shared.decoder.decode(T.self, from: Data(contentsOf: url))
    }

    func testUser() throws {
        let u: User = try fixture("user")
        XCTAssertEqual(u.displayName, "Fixture Pilot")
        XCTAssertEqual(u.firstName, "Fixture")
        XCTAssertFalse(u.profile.onboarded)
    }

    func testPlanAndPreview() throws {
        let p: Plan = try fixture("plan")
        XCTAssertGreaterThan(p.workouts.count, 50)
        XCTAssertEqual(p.summary.phases.first?.planet, "dunerra")
        XCTAssertNotNil(p.summary.paces)
        let preview: PlanPreview = try fixture("plan_preview")
        XCTAssertGreaterThan(preview.summary.weeks, 10)
    }

    func testDashboard() throws {
        let d: Dashboard = try fixture("dashboard")
        XCTAssertNotNil(d.plan)
        XCTAssertEqual(d.recovery.today?.sleep, 4)
        XCTAssertGreaterThan(d.game.xp, 0)
        XCTAssertFalse(Droid.message(d, name: "Fixture Pilot").isEmpty)
    }

    func testRunsAndDetail() throws {
        let list: RunList = try fixture("runs")
        XCTAssertEqual(list.runs.count, 2)
        let detail: RunDetail = try fixture("run_detail")
        XCTAssertTrue(detail.hasRoute)
        XCTAssertGreaterThan(Geo.decodePolyline(detail.route ?? "").count, 10)
        let saved: RunSaveResponse = try fixture("run_save")
        XCTAssertNotNil(saved.reward)
        XCTAssertFalse(saved.duplicate)
    }

    func testGameStatsHangarSpotifySessions() throws {
        let g: GameState = try fixture("game")
        XCTAssertEqual(g.planets.count, 6)
        let s: Stats = try fixture("stats")
        XCTAssertFalse(s.weeks.isEmpty)
        let h: Hangar = try fixture("hangar")
        XCTAssertTrue(h.items.contains { $0.code == "droid_classic" && $0.owned })
        let sp: SpotifyStatus = try fixture("spotify_status")
        XCTAssertFalse(sp.connected)
        let sess: SessionList = try fixture("sessions")
        XCTAssertEqual(sess.sessions.filter(\.current).count, 1)
        let c: CheckInResponse = try fixture("checkin")
        XCTAssertEqual(c.today?.level, "green")
    }

    func testSoundtrackEncodesExplicitNulls() throws {
        let s = SoundtrackSettings(easy: SpotifyItem(uri: "spotify:playlist:37i9dQZF1DX8NTLI2TtZa6", name: "Run"), long: nil,
                                   quality: nil, race: nil, power: nil, autoplay: true, shuffle: false)
        let obj = try JSONSerialization.jsonObject(with: APIClient.shared.encoder.encode(s)) as? [String: Any]
        XCTAssertTrue(obj?["long"] is NSNull)
        XCTAssertEqual((obj?["easy"] as? [String: Any])?["uri"] as? String, "spotify:playlist:37i9dQZF1DX8NTLI2TtZa6")
        XCTAssertEqual(s.easy?.openURL.absoluteString, "https://open.spotify.com/playlist/37i9dQZF1DX8NTLI2TtZa6")
    }
}
