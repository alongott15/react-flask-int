import AuthenticationServices
import UIKit

/// Spotify ("ship's radio"). All calls go through the Rebel Run server — Spotify tokens never reach the phone.
enum SpotifyAPI {
    static func status() async throws -> SpotifyStatus { try await APIClient.shared.get("/spotify/status") }

    @discardableResult
    static func play(_ slot: SoundtrackSlot) async throws -> SpotifyPlayResult {
        try await APIClient.shared.post("/spotify/play", ["slot": slot.rawValue])
    }

    static func control(_ action: String) async throws {
        let _: OK = try await APIClient.shared.post("/spotify/control", ["action": action])
    }

    static func now() async throws -> NowPlaying { try await APIClient.shared.get("/spotify/now") }

    static func playlists() async throws -> [SpotifyItem] {
        let r: SpotifyItems = try await APIClient.shared.get("/spotify/playlists")
        return r.items
    }

    static func search(_ q: String) async throws -> [SpotifyItem] {
        let r: SpotifyItems = try await APIClient.shared.get("/spotify/search", query: [URLQueryItem(name: "q", value: q)])
        return r.items
    }

    static func save(_ s: SoundtrackSettings) async throws -> SpotifyStatus {
        try await APIClient.shared.put("/spotify/settings", s)
    }

    static func disconnect() async throws -> SpotifyStatus { try await APIClient.shared.post("/spotify/disconnect") }
}

/// Connects Spotify with ASWebAuthenticationSession.
/// The server hands out a one-time link; a browser-bound cookie ties the Spotify callback to this sign-in,
/// and the server finally redirects to rebelrun://spotify?result=…
final class SpotifyAuth: NSObject, ASWebAuthenticationPresentationContextProviding {
    static let shared = SpotifyAuth()
    private var session: ASWebAuthenticationSession?

    enum Result { case connected, denied, error }

    @MainActor
    func connect() async throws -> Result {
        let r: SpotifyConnect = try await APIClient.shared.post("/spotify/connect", ["client": "ios"])
        guard let url = URL(string: r.url), url.scheme == "https" || url.host == "localhost" || url.host == "127.0.0.1" else {
            throw APIError.decoding("Bad Spotify link")
        }
        let callback: URL = try await withCheckedThrowingContinuation { c in
            let s = ASWebAuthenticationSession(url: url, callbackURLScheme: "rebelrun") { url, error in
                if let url { c.resume(returning: url) } else { c.resume(throwing: error ?? APIError.network) }
            }
            s.presentationContextProvider = self
            s.prefersEphemeralWebBrowserSession = false
            session = s
            s.start()
        }
        session = nil
        return Self.parse(callback)
    }

    static func parse(_ url: URL) -> Result {
        guard url.scheme == "rebelrun", url.host == "spotify" else { return .error }
        let result = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first { $0.name == "result" }?.value
        switch result {
        case "connected": return .connected
        case "denied": return .denied
        default: return .error
        }
    }

    /// Callback URLs normally come back through the auth session; this handles any that arrive via openURL.
    func handle(_ url: URL) {}

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        MainActor.assumeIsolated {
            let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            return scenes.flatMap(\.windows).first(where: \.isKeyWindow) ?? ASPresentationAnchor()
        }
    }
}
