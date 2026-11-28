import LocalAuthentication
import SwiftUI

/// Optional Face ID / passcode lock, shown when returning to the app after a few minutes away.
@MainActor
@Observable
final class AppLock {
    var locked = false
    private(set) var enabled: Bool
    private var backgroundedAt: Date?
    private static let key = "appLockEnabled"
    private static let grace: TimeInterval = 120

    init() {
        enabled = UserDefaults.standard.bool(forKey: Self.key)
        locked = enabled
    }

    var biometryName: String {
        let ctx = LAContext()
        _ = ctx.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: nil)
        switch ctx.biometryType {
        case .faceID: return "Face ID"
        case .touchID: return "Touch ID"
        case .opticID: return "Optic ID"
        default: return "Passcode"
        }
    }

    var available: Bool { LAContext().canEvaluatePolicy(.deviceOwnerAuthentication, error: nil) }

    func didEnterBackground() { backgroundedAt = Date() }

    func didBecomeActive(running: Bool) {
        guard enabled, !running, let t = backgroundedAt else { return }
        if Date().timeIntervalSince(t) > Self.grace { locked = true }
        backgroundedAt = nil
    }

    func unlock() async {
        let ctx = LAContext()
        ctx.localizedCancelTitle = "Not now"
        do {
            if try await ctx.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Unlock Rebel Run") { locked = false }
        } catch {
            // stay locked; the pilot can try again
        }
    }

    /// Turning the lock on requires a successful authentication first.
    func setEnabled(_ on: Bool) async {
        if !on { store(false); return }
        let ctx = LAContext()
        if (try? await ctx.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Turn on app lock")) == true {
            store(true)
        }
    }

    private func store(_ on: Bool) {
        enabled = on
        UserDefaults.standard.set(on, forKey: Self.key)
    }
}

struct LockScreen: View {
    @Environment(AppLock.self) private var lock
    var body: some View {
        VStack(spacing: 22) {
            Spacer()
            DroidView(size: 110)
            Text("Rebel Run is locked").font(AppFont.display(24)).foregroundStyle(Theme.text)
            Text("Your logbook stays private until you unlock.").font(AppFont.body(15)).foregroundStyle(Theme.textDim)
            Spacer()
            Button { Task { await lock.unlock() } } label: {
                Label("Unlock with \(lock.biometryName)", systemImage: "faceid")
            }
            .buttonStyle(.blade)
            .padding(.horizontal, 24)
            .padding(.bottom, 30)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(SpaceBackground())
        .task { await lock.unlock() }
    }
}
