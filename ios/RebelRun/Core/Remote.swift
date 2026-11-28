import SwiftUI

/// Loads one API resource for a screen, with loading / error states and pull-to-refresh.
@MainActor
@Observable
final class Remote<T: Decodable> {
    var value: T?
    var error: Error?
    var loading = false
    private let load: () async throws -> T

    init(_ load: @escaping () async throws -> T) { self.load = load }

    convenience init(_ path: String) {
        self.init { try await APIClient.shared.get(path) }
    }

    func refresh() async {
        loading = true
        defer { loading = false }
        do {
            value = try await load()
            error = nil
        } catch {
            if value == nil { self.error = error }
        }
    }
}

/// Renders a Remote's state: spinner, error with retry, or content.
struct RemoteView<T: Decodable, Content: View>: View {
    var remote: Remote<T>
    @ViewBuilder var content: (T) -> Content

    var body: some View {
        if let v = remote.value {
            content(v)
        } else if let e = remote.error {
            ErrorStateView(error: e) { await remote.refresh() }
        } else {
            LoadingView()
        }
    }
}
