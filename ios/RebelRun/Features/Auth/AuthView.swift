import SwiftUI

/// Sign in / enlist. Password (with iCloud Keychain autofill) or passkey.
struct AuthView: View {
    @Environment(AppModel.self) private var app
    @State private var mode: Mode = .signIn
    @State private var name = ""
    @State private var email = ""
    @State private var password = ""
    @State private var invite = ""
    @State private var error: String?
    @State private var passkeys = PasskeyService()

    enum Mode: String, CaseIterable { case signIn = "Sign in", enlist = "Enlist" }

    private var registration: String { app.authConfig?.registration ?? "open" }

    var body: some View {
        ScrollView {
            VStack(spacing: 22) {
                VStack(spacing: 10) {
                    DroidView(size: 92)
                    Text("REBEL RUN").font(AppFont.display(30, .heavy)).tracking(6).foregroundStyle(Theme.text)
                    Text(mode == .signIn ? "Welcome back, courier." : "The Rebellion needs runners.")
                        .font(AppFont.body(16)).foregroundStyle(Theme.textDim)
                }
                .padding(.top, 28)

                if registration != "closed" {
                    Picker("", selection: $mode) {
                        ForEach(Mode.allCases, id: \.self) { Text($0.rawValue) }
                    }
                    .pickerStyle(.segmented)
                }

                VStack(alignment: .leading, spacing: 14) {
                    if mode == .enlist {
                        FieldLabel(text: "Pilot name")
                        TextField("", text: $name, prompt: Text("What should the crew call you?").foregroundStyle(Theme.textFaint))
                            .textContentType(.nickname)
                            .holoField()
                            .accessibilityIdentifier("nameField")
                    }
                    FieldLabel(text: "Email")
                    TextField("", text: $email, prompt: Text("you@example.com").foregroundStyle(Theme.textFaint))
                        .textContentType(.username)
                        .keyboardType(.emailAddress)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .holoField()
                        .accessibilityIdentifier("emailField")
                    FieldLabel(text: "Password")
                    SecureField("", text: $password, prompt: Text(mode == .enlist ? "At least 10 characters" : "").foregroundStyle(Theme.textFaint))
                        .textContentType(AppEnv.isUITesting ? nil : (mode == .enlist ? .newPassword : .password))
                        .submitLabel(.go)
                        .onSubmit { Task { await submit() } }
                        .holoField()
                        .accessibilityIdentifier("passwordField")
                    if mode == .enlist && registration == "invite" {
                        FieldLabel(text: "Invite code")
                        TextField("", text: $invite).textInputAutocapitalization(.never).autocorrectionDisabled().holoField()
                    }
                    if let error {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .font(AppFont.body(14)).foregroundStyle(Theme.danger)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    AsyncButton { await submit() } label: { Text(mode == .signIn ? "Sign in" : "Enlist") }
                        .buttonStyle(.blade)
                        .disabled(!canSubmit)
                        .accessibilityIdentifier("authSubmit")
                        .padding(.top, 4)

                    if mode == .signIn {
                        HStack {
                            Rectangle().fill(Theme.line).frame(height: 1)
                            Text("or").font(AppFont.body(13)).foregroundStyle(Theme.textFaint)
                            Rectangle().fill(Theme.line).frame(height: 1)
                        }
                        AsyncButton { await passkeySignIn() } label: {
                            Label("Sign in with a passkey", systemImage: "person.badge.key.fill")
                        }
                        .buttonStyle(.bladeSecondary)
                    }
                }
                .holo(hud: true, padding: 18)

                Button {
                    app.forgetServer()
                } label: {
                    Label("Base: \(app.serverHost) · change", systemImage: "antenna.radiowaves.left.and.right")
                        .font(AppFont.body(13)).foregroundStyle(Theme.textFaint)
                }
            }
            .padding(Theme.gutter)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(SpaceBackground())
        .onChange(of: mode) { _, _ in error = nil }
    }

    private var canSubmit: Bool {
        !email.isEmpty && !password.isEmpty && (mode == .signIn || !name.trimmingCharacters(in: .whitespaces).isEmpty)
    }

    private func submit() async {
        guard canSubmit else { return }
        error = nil
        do {
            if mode == .signIn {
                try await app.login(email: email.trimmingCharacters(in: .whitespaces), password: password)
            } else {
                try await app.register(name: name.trimmingCharacters(in: .whitespaces), email: email.trimmingCharacters(in: .whitespaces),
                                       password: password, invite: invite)
            }
            password = ""
        } catch {
            self.error = error.localizedDescription
        }
    }

    private func passkeySignIn() async {
        error = nil
        do {
            let me = try await passkeys.signIn(api: app.api)
            await app.signedIn(me)
        } catch PasskeyService.PasskeyError.cancelled {
            // nothing to show
        } catch {
            self.error = error.localizedDescription
        }
    }
}
