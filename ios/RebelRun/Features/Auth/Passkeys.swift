import AuthenticationServices
import UIKit

enum Base64URL {
    static func decode(_ s: String) -> Data? {
        var b = s.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        while b.count % 4 != 0 { b += "=" }
        return Data(base64Encoded: b)
    }

    static func encode(_ d: Data) -> String {
        d.base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }
}

/// Native passkeys (WebAuthn) via AuthenticationServices.
/// Requires the Associated Domains entitlement `webcredentials:<your server host>` and the server's
/// APPLE_APP_IDS setting so it publishes /.well-known/apple-app-site-association (see ios/README.md).
final class PasskeyService: NSObject, ASAuthorizationControllerDelegate, ASAuthorizationControllerPresentationContextProviding {
    private var continuation: CheckedContinuation<ASAuthorization, Error>?
    private var controller: ASAuthorizationController?

    enum PasskeyError: LocalizedError {
        case badOptions, cancelled, notAssociated(String), failed(String)
        var errorDescription: String? {
            switch self {
            case .badOptions: return "The server sent an unexpected passkey request."
            case .cancelled: return "Passkey request cancelled."
            case let .notAssociated(host):
                return "This build isn't linked to \(host) for passkeys yet. Sign in with your password, or see the iOS README to enable passkeys."
            case let .failed(m): return m
            }
        }
    }

    @MainActor
    func signIn(api: APIClient) async throws -> User {
        let opts = try await api.postJSONObject("/auth/passkeys/login/options", json: [:])
        guard let challengeStr = opts["challenge"] as? String, let challenge = Base64URL.decode(challengeStr) else { throw PasskeyError.badOptions }
        let rpId = (opts["rpId"] as? String) ?? api.baseURL?.host ?? ""
        let provider = ASAuthorizationPlatformPublicKeyCredentialProvider(relyingPartyIdentifier: rpId)
        let request = provider.createCredentialAssertionRequest(challenge: challenge)
        let auth = try await perform(request, host: rpId)
        guard let cred = auth.credential as? ASAuthorizationPlatformPublicKeyCredentialAssertion else { throw PasskeyError.badOptions }
        let id = Base64URL.encode(cred.credentialID)
        let response: [String: Any] = [
            "clientDataJSON": Base64URL.encode(cred.rawClientDataJSON),
            "authenticatorData": Base64URL.encode(cred.rawAuthenticatorData),
            "signature": Base64URL.encode(cred.signature),
            "userHandle": Base64URL.encode(cred.userID),
        ]
        let credential: [String: Any] = [
            "id": id, "rawId": id, "type": "public-key", "response": response,
            "clientExtensionResults": [String: Any](), "authenticatorAttachment": "platform",
        ]
        return try await api.postJSON("/auth/passkeys/login/verify", json: ["credential": credential])
    }

    @MainActor
    func register(api: APIClient, password: String, name: String) async throws {
        let opts = try await api.postJSONObject("/auth/passkeys/register/options", json: ["password": password])
        guard let challengeStr = opts["challenge"] as? String, let challenge = Base64URL.decode(challengeStr),
              let rp = opts["rp"] as? [String: Any], let rpId = rp["id"] as? String,
              let user = opts["user"] as? [String: Any], let userIdStr = user["id"] as? String,
              let userId = Base64URL.decode(userIdStr), let userName = user["name"] as? String else { throw PasskeyError.badOptions }
        let provider = ASAuthorizationPlatformPublicKeyCredentialProvider(relyingPartyIdentifier: rpId)
        let request = provider.createCredentialRegistrationRequest(challenge: challenge, name: userName, userID: userId)
        let auth = try await perform(request, host: rpId)
        guard let cred = auth.credential as? ASAuthorizationPlatformPublicKeyCredentialRegistration,
              let attestation = cred.rawAttestationObject else { throw PasskeyError.badOptions }
        let id = Base64URL.encode(cred.credentialID)
        let credential: [String: Any] = [
            "id": id, "rawId": id, "type": "public-key",
            "response": [
                "clientDataJSON": Base64URL.encode(cred.rawClientDataJSON),
                "attestationObject": Base64URL.encode(attestation),
                "transports": ["internal", "hybrid"],
            ] as [String: Any],
            "clientExtensionResults": [String: Any](), "authenticatorAttachment": "platform",
        ]
        let _: OK = try await api.postJSON("/auth/passkeys/register/verify", json: ["credential": credential, "name": name])
    }

    private func perform(_ request: ASAuthorizationRequest, host: String) async throws -> ASAuthorization {
        do {
            return try await withCheckedThrowingContinuation { c in
                continuation = c
                let ctrl = ASAuthorizationController(authorizationRequests: [request])
                ctrl.delegate = self
                ctrl.presentationContextProvider = self
                controller = ctrl
                ctrl.performRequests()
            }
        } catch let e as ASAuthorizationError {
            switch e.code {
            case .canceled: throw PasskeyError.cancelled
            case .failed where (e as NSError).localizedDescription.localizedCaseInsensitiveContains("associated"):
                throw PasskeyError.notAssociated(host)
            default:
                let msg = (e as NSError).localizedDescription
                if msg.localizedCaseInsensitiveContains("associated") || msg.localizedCaseInsensitiveContains("not allowed") {
                    throw PasskeyError.notAssociated(host)
                }
                throw PasskeyError.failed(msg)
            }
        }
    }

    func authorizationController(controller: ASAuthorizationController, didCompleteWithAuthorization authorization: ASAuthorization) {
        continuation?.resume(returning: authorization)
        continuation = nil
        self.controller = nil
    }

    func authorizationController(controller: ASAuthorizationController, didCompleteWithError error: Error) {
        continuation?.resume(throwing: error)
        continuation = nil
        self.controller = nil
    }

    func presentationAnchor(for controller: ASAuthorizationController) -> ASPresentationAnchor {
        MainActor.assumeIsolated {
            let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            return scenes.flatMap(\.windows).first(where: \.isKeyWindow) ?? ASPresentationAnchor()
        }
    }
}
