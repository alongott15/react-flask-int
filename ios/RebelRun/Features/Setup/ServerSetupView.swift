import SwiftUI

/// First launch: point the app at your Rebel Run server (the Flask backend).
struct ServerSetupView: View {
    @Environment(AppModel.self) private var app
    @State private var address = ""
    @State private var error: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                VStack(spacing: 14) {
                    DroidView(size: 110)
                    Text("REBEL RUN").font(AppFont.display(34, .heavy)).tracking(6).foregroundStyle(Theme.text)
                    Text("Your marathon campaign across the galaxy.")
                        .font(AppFont.body(16)).foregroundStyle(Theme.textDim)
                }
                .frame(maxWidth: .infinity)
                .padding(.top, 40)

                VStack(alignment: .leading, spacing: 12) {
                    Kicker("Connect to base")
                    Text("Rebel Run keeps your plan and logbook on your own server. Enter its address.")
                        .font(AppFont.body(15)).foregroundStyle(Theme.textDim)
                    FieldLabel(text: "Server address")
                    TextField("", text: $address, prompt: Text("rebelrun.example.com").foregroundStyle(Theme.textFaint))
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                        .textContentType(.URL)
                        .submitLabel(.go)
                        .onSubmit { Task { await connect() } }
                        .holoField()
                        .accessibilityIdentifier("serverField")
                    if let error {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .font(AppFont.body(14)).foregroundStyle(Theme.danger)
                    }
                    AsyncButton { await connect() } label: { Text("Connect") }
                        .buttonStyle(.blade)
                        .disabled(address.trimmingCharacters(in: .whitespaces).isEmpty)
                    Text("HTTPS is required. Plain http:// only works for a server on this network (localhost or *.local) while developing.")
                        .font(AppFont.body(12)).foregroundStyle(Theme.textFaint)
                }
                .holo(hud: true, padding: 18)
            }
            .padding(Theme.gutter)
        }
        .background(SpaceBackground())
        .scrollDismissesKeyboard(.interactively)
    }

    private func connect() async {
        error = nil
        do { try await app.setServer(address) } catch { self.error = error.localizedDescription }
    }
}
