import Foundation
import Security
import LocalAuthentication

struct UpdateAccess {
    static let origin = URL(string: "https://updates.eighthclimelabs.com")!
    static let feed = origin.appendingPathComponent("syntax/appcast.xml")
    static func normalized(_ input: String) throws -> String {
        let value = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard value.range(of: #"^snt_[a-f0-9]{32}_[A-Za-z0-9_-]{43}$"#, options: .regularExpression) != nil else {
            throw UpdateFailure.message("Enter the complete Syntax activation code for this Mac.")
        }
        return value
    }
    static func permitted(_ url: URL?) -> Bool {
        guard let url, url.scheme == "https", url.host == origin.host, url.port == nil || url.port == 443,
              url.user == nil, url.password == nil, url.query == nil, url.fragment == nil else { return false }
        let path = url.path
        return path.hasPrefix("/syntax/") && !path.contains("..") && !path.contains("\\")
    }
}

/// A device-only credential: never synced with a library or copied into an app bundle.
struct UpdateCredentialStore {
    var service: String = AppEnvironment.current.namespace + ".updates"
    private var query: [String: Any] { [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: "installation"] }
    func read(interactive: Bool = false) throws -> String? {
        var q = query; q[kSecReturnData as String] = true; q[kSecMatchLimit as String] = kSecMatchLimitOne
        if !interactive { let context = LAContext(); context.interactionNotAllowed = true; q[kSecUseAuthenticationContext as String] = context }
        var result: CFTypeRef?; let status = SecItemCopyMatching(q as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data, let value = String(data: data, encoding: .utf8) else {
            throw UpdateFailure.message("Update access is unavailable in Keychain (\(status)). Open Settings → General to reconnect this Mac.")
        }
        return try UpdateAccess.normalized(value)
    }
    func write(_ value: String) throws {
        let value = try UpdateAccess.normalized(value), data = Data(value.utf8)
        let status = SecItemUpdate(query as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        if status == errSecItemNotFound {
            var q = query; q[kSecValueData as String] = data; q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            let added = SecItemAdd(q as CFDictionary, nil)
            guard added == errSecSuccess else { throw UpdateFailure.message("Could not save update access in Keychain (\(added)).") }
        } else if status != errSecSuccess { throw UpdateFailure.message("Could not save update access in Keychain (\(status)).") }
    }
}

/// Never forward the private authorization header to a redirect destination.
final class UpdateAccessSession: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    func validate(_ token: String) async throws {
        var request = URLRequest(url: UpdateAccess.origin.appendingPathComponent("syntax/access"))
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization"); request.timeoutInterval = 20
        let configuration = URLSessionConfiguration.ephemeral
        let session = URLSession(configuration: configuration, delegate: self, delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let (_, response) = try await session.data(for: request)
        guard let response = response as? HTTPURLResponse else { throw UpdateFailure.message("The update service did not respond.") }
        guard response.statusCode == 204 else {
            if response.statusCode == 401 || response.statusCode == 403 { throw UpdateFailure.message("This activation code is invalid or has been revoked.") }
            throw UpdateFailure.message("The private update service is unavailable. Try again later.")
        }
    }
}

enum UpdateFailure {
    static func message(_ value:String)->NSError { NSError(domain:"Syntax.Updates",code:1,userInfo:[NSLocalizedDescriptionKey:value]) }
}
