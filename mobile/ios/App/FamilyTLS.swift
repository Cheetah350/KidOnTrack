import Foundation
import Security
import CryptoKit

/// App-private trust for exactly one HTTPS origin. No invitation or session
/// credential is retained here. The app never installs a system trust root.
struct FamilyTLS: Sendable {
    let origin: String
    let host: String
    let port: Int
    let der: Data
    let fingerprint: String

    init(_ qr: FamilyQR) throws {
        let issuer = try FamilyIssuer(qr.der, host: qr.host)
        guard let ca = SecCertificateCreateWithData(nil, qr.der as CFData),
              SecCertificateCopyData(ca) as Data == qr.der, let key = SecCertificateCopyKey(ca),
              SecKeyVerifySignature(key, .ecdsaSignatureMessageX962SHA256,
                                    issuer.signed as CFData, issuer.signature as CFData, nil) else {
            throw FamilyQR.Failure.invalid
        }
        origin = qr.origin
        host = qr.host
        port = qr.port
        der = qr.der
        fingerprint = SHA256.hash(data: qr.der).map { String(format: "%02x", $0) }.joined()
    }

    func accepts(_ trust: SecTrust, host: String, port: Int) -> Bool {
        guard host == self.host, port == self.port,
              (try? FamilyIssuer(der, host: host)) != nil,
              let ca = SecCertificateCreateWithData(nil, der as CFData),
              SecTrustSetNetworkFetchAllowed(trust, false) == errSecSuccess,
              SecTrustSetPolicies(trust, SecPolicyCreateSSL(true, host as CFString)) == errSecSuccess,
              SecTrustSetAnchorCertificates(trust, [ca] as CFArray) == errSecSuccess,
              SecTrustSetAnchorCertificatesOnly(trust, true) == errSecSuccess,
              SecTrustEvaluateWithError(trust, nil),
              let chain = SecTrustCopyCertificateChain(trust) as? [SecCertificate],
              chain.count == 2, SecCertificateCopyData(chain[1]) as Data == der,
              SecCertificateCopyData(chain[0]) as Data != der,
              (try? FamilyIssuer.checkLeaf(SecCertificateCopyData(chain[0]) as Data, host: host)) != nil else { return false }
        return true
    }
}

enum FamilyTrustStore {
    private static let marker = "kot.private-issuer.sha256"
    private static var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "org.kidontrack.app.private-issuer.v1",
         kSecAttrAccount as String: "family"]
    }

    /// Reject a missing, inaccessible, malformed or different binding. The
    /// marker is written before the origin and detects Keychain loss on restore.
    static func read(origin: String) throws -> FamilyTLS? {
        var request = query
        request[kSecReturnData as String] = true
        var item: CFTypeRef?
        let status = SecItemCopyMatching(request as CFDictionary, &item)
        let markerValue = UserDefaults.standard.object(forKey: marker)
        if status == errSecItemNotFound && markerValue == nil { return nil }
        guard status == errSecSuccess, let bytes = item as? Data, bytes.count <= 3072,
              let text = String(data: bytes, encoding: .ascii), text.hasSuffix("|") else { throw FamilyQR.Failure.invalid }
        let pin = try FamilyTLS(FamilyQR(text))
        guard pin.origin == origin, pin.fingerprint == markerValue as? String else { throw FamilyQR.Failure.invalid }
        return pin
    }

    static func save(_ pin: FamilyTLS) throws {
        var item = query
        let record = Data(("KOT1|" + pin.origin + "|" + pin.der.base64EncodedString() + "|").utf8)
        item[kSecValueData as String] = record
        item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        let status = SecItemAdd(item as CFDictionary, nil)
        if status == errSecDuplicateItem {
            let update = [kSecValueData as String: record]
            guard SecItemUpdate(query as CFDictionary, update as CFDictionary) == errSecSuccess else { throw FamilyQR.Failure.invalid }
        } else if status != errSecSuccess { throw FamilyQR.Failure.invalid }
        UserDefaults.standard.set(pin.fingerprint, forKey: marker)
        guard try read(origin: pin.origin) != nil else { throw FamilyQR.Failure.invalid }
    }

    static func erase() throws {
        let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw FamilyQR.Failure.invalid }
        UserDefaults.standard.removeObject(forKey: marker)
    }
}

/// One immutable context per ephemeral URLSession. A pinned challenge can
/// never fall back to another issuer, the system roots, or a redirect.
final class FamilyTransport: NSObject, URLSessionTaskDelegate {
    private let pin: FamilyTLS?
    init(pin: FamilyTLS?) { self.pin = pin; super.init() }
    convenience init(origin: String) throws {
        try self.init(pin: FamilyTrustStore.read(origin: origin))
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard let pin else { completionHandler(.performDefaultHandling, nil); return }
        let space = challenge.protectionSpace
        guard space.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              space.protocol == "https", challenge.previousFailureCount == 0,
              let trust = space.serverTrust, pin.accepts(trust, host: space.host, port: space.port) else {
            completionHandler(.cancelAuthenticationChallenge, nil); return
        }
        completionHandler(.useCredential, URLCredential(trust: trust))
    }
}
