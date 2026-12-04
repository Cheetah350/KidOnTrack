import Foundation
import CryptoKit

/// Typed verification primitive for an immutable staged shell, not a WKWebView loader.
enum ShellVerifier {
    struct Asset {
        let url: String
        let bytes: Int
        let sha256: String
    }
    private static let limit = 8 * 1024 * 1024
    private static let format = "kidontrack-web-shell-ed25519-v1"

    private static func hex<D: Sequence>(_ bytes: D) -> String where D.Element == UInt8 {
        bytes.map { String(format: "%02x", $0) }.joined()
    }
    private static func isHex(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }
    private static func decodedHex(_ value: String) -> Data? {
        guard isHex(value) else { return nil }
        let chars = Array(value.utf8)
        func digit(_ b: UInt8) -> UInt8 { b <= 57 ? b-48 : b-87 }
        return Data(stride(from: 0, to: 64, by: 2).map { digit(chars[$0])*16 + digit(chars[$0+1]) })
    }
    private static func identity(_ assets: [Asset], workerHash: String) -> String? {
        guard (1...256).contains(assets.count), isHex(workerHash) else { return nil }
        var total = 0, seen = Set<String>(), files = Set<String>(), entries = [String]()
        for asset in assets {
            guard let file = ShellPackageMetadata.physicalPath(asset.url), isHex(asset.sha256), asset.bytes >= 0,
                  asset.bytes <= limit-total, seen.insert(asset.url).inserted, files.insert(file).inserted else { return nil }
            total += asset.bytes
            entries.append("{\"bytes\":\(asset.bytes),\"sha256\":\"\(asset.sha256)\",\"url\":\"\(asset.url)\"}")
        }
        guard seen.contains("/") else { return nil }
        let canonical = "{\"assets\":[" + entries.joined(separator: ",") +
            "],\"protocol\":1,\"worker_sha256\":\"\(workerHash)\"}"
        return hex(SHA256.hash(data: Data(canonical.utf8)))
    }
    private static func matches(_ stream: InputStream, maximum: Int, exact: Int?, expected: String) -> Bool {
        stream.open(); defer { stream.close() }
        var digest = SHA256(), total = 0, buffer = [UInt8](repeating: 0, count: 8192)
        while true {
            let count = buffer.withUnsafeMutableBufferPointer { stream.read($0.baseAddress!, maxLength: $0.count) }
            if count == 0 { break }
            guard count > 0, count <= maximum-total else { return false }
            total += count; digest.update(data: Data(buffer.prefix(count)))
        }
        return (exact == nil || total == exact) && hex(digest.finalize()) == expected
    }

    /// The caller must provide independently authenticated pins and a private immutable staging source.
    static func verify(assets: [Asset], workerHash: String, signatureFormat: String,
                       declaredBundle: String, declaredKey: String, signature: String,
                       rawKey: Data, expectedKey: String, expectedBundle: String,
                       source: (String) throws -> InputStream) -> Bool {
        guard rawKey.count == 32, signatureFormat == format, isHex(expectedKey),
              expectedBundle == declaredBundle, expectedKey == declaredKey,
              hex(SHA256.hash(data: rawKey)) == expectedKey,
              identity(assets, workerHash: workerHash) == expectedBundle,
              let bundle = decodedHex(expectedBundle), signature.utf8.count == 88,
              let sig = Data(base64Encoded: signature), sig.count == 64,
              sig.base64EncodedString() == signature else { return false }
        do {
            let key = try Curve25519.Signing.PublicKey(rawRepresentation: rawKey)
            var payload = Data("KidOnTrack web shell signature v1".utf8)
            payload.append(0); payload.append(bundle)
            guard key.isValidSignature(sig, for: payload) else { return false }
            for asset in assets {
                guard matches(try source(asset.url), maximum: asset.bytes, exact: asset.bytes,
                              expected: asset.sha256) else { return false }
            }
            return matches(try source("/sw.js"), maximum: limit, exact: nil, expected: workerHash)
        } catch { return false }
    }
}
