import Foundation
import Security

/// Tiny Keychain wrapper. Items are only readable after first unlock, never synced or backed up off this device.
enum Keychain {
    private static let service = "run.rebel.app"

    static func set(_ data: Data, for account: String) {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
        ]
        let attrs: [String: Any] = [
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]
        let status = SecItemUpdate(query as CFDictionary, attrs as CFDictionary)
        if status == errSecItemNotFound {
            var add = query
            add.merge(attrs) { $1 }
            SecItemAdd(add as CFDictionary, nil)
        }
    }

    static func get(_ account: String) -> Data? {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        var out: AnyObject?
        guard SecItemCopyMatching(query as CFDictionary, &out) == errSecSuccess else { return nil }
        return out as? Data
    }

    static func delete(_ account: String) {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
        ]
        SecItemDelete(query as CFDictionary)
    }
}

/// Holds the session and CSRF cookies for the Rebel Run server in the Keychain.
/// URLSession's own cookie store is disabled so nothing is written to disk in plain files.
final class CookieJar {
    private let lock = NSLock()
    private var cookies: [String: String] = [:]
    private var host: String?
    private let account = "cookies"

    init() {
        if let data = Keychain.get(account),
           let saved = try? JSONDecoder().decode(Saved.self, from: data) {
            cookies = saved.cookies
            host = saved.host
        }
    }

    private struct Saved: Codable { var host: String?; var cookies: [String: String] }

    static func isRelevant(_ name: String) -> Bool {
        name.hasPrefix("rebelrun_") || name.hasPrefix("__Host-rebelrun_")
    }

    func bind(to url: URL) {
        lock.lock(); defer { lock.unlock() }
        if host != url.host { cookies = [:]; host = url.host; persist() }
    }

    func update(from response: HTTPURLResponse, url: URL) {
        let fields = response.allHeaderFields.reduce(into: [String: String]()) { acc, kv in
            if let k = kv.key as? String, let v = kv.value as? String { acc[k] = v }
        }
        let parsed = HTTPCookie.cookies(withResponseHeaderFields: fields, for: url)
        guard !parsed.isEmpty else { return }
        lock.lock(); defer { lock.unlock() }
        var changed = false
        for c in parsed where Self.isRelevant(c.name) {
            if c.value.isEmpty || (c.expiresDate.map { $0 <= Date() } ?? false) {
                if cookies.removeValue(forKey: c.name) != nil { changed = true }
            } else if cookies[c.name] != c.value {
                cookies[c.name] = c.value
                changed = true
            }
        }
        if changed { persist() }
    }

    var cookieHeader: String? {
        lock.lock(); defer { lock.unlock() }
        guard !cookies.isEmpty else { return nil }
        return cookies.sorted { $0.key < $1.key }.map { "\($0.key)=\($0.value)" }.joined(separator: "; ")
    }

    var csrfToken: String? {
        lock.lock(); defer { lock.unlock() }
        return cookies["__Host-rebelrun_csrf"] ?? cookies["rebelrun_csrf"]
    }

    var hasSession: Bool {
        lock.lock(); defer { lock.unlock() }
        return cookies["__Host-rebelrun_session"] != nil || cookies["rebelrun_session"] != nil
    }

    func clear() {
        lock.lock(); defer { lock.unlock() }
        cookies = [:]
        persist()
    }

    private func persist() {
        if let data = try? JSONEncoder().encode(Saved(host: host, cookies: cookies)) {
            Keychain.set(data, for: account)
        }
    }
}
