import Foundation
#if canImport(Security)
import Security
#endif

@main enum PrivateTrustContracts {
    static func main() throws {
        let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        func bytes(_ file: String) throws -> Data { try Data(contentsOf: directory.appendingPathComponent(file)) }
        func raw(_ file: String) throws -> String { String(decoding: try bytes(file), as: UTF8.self) }
        let card = try raw("family.qr")
        let qr = try FamilyQR(card), invite = try FamilyQR(raw("invite.qr"))
        let origin = "https://192.168.1.12:8443"
        precondition(qr.origin == origin && qr.invitation.absoluteString == origin + "/")
        precondition(invite.invitation.absoluteString == origin + "/#pair=" + String(repeating: "A", count: 43))
        precondition(PrivateOrigin.health(invite.invitation)?.absoluteString == origin + "/api/health")
        for badOrigin in ["http://192.168.1.12:8443", "https://127.0.0.1:8443", "https://8.8.8.8:8443",
                          "https://172.32.0.1:8443", "https://192.168.01.12:8443", "https://192.168.1.12",
                          "https://192.168.1.12:443", "https://192.168.1.12:08443", "https://192.168.1.12:65536",
                          "https://user@192.168.1.12:8443", origin + "/", origin + "?a=1", origin + "#pair"] {
            precondition((try? FamilyQR(card.replacingOccurrences(of: origin, with: badOrigin))) == nil)
        }
        let base64 = qr.der.base64EncodedString()
        for bad in [card + "|", String(card.dropLast()), " " + card, card + "\n", card + "oops",
                    card + String(repeating: "A", count: 44), card + String(repeating: "+", count: 43),
                    card.replacingOccurrences(of: "KOT1", with: "KOT2"),
                    card.replacingOccurrences(of: base64, with: base64 + "="),
                    card.replacingOccurrences(of: base64, with: String(repeating: "A", count: 5000))] {
            precondition((try? FamilyQR(bad)) == nil)
        }
        let issuer = try FamilyIssuer(qr.der, host: qr.host)
        precondition((try? FamilyIssuer(qr.der, host: qr.host, now: issuer.expires)) == nil)
        precondition((try? FamilyIssuer(qr.der, host: qr.host, now: .distantPast)) == nil)
        precondition((try? FamilyIssuer(qr.der, host: "192.168.1.13")) == nil)
        precondition((try? FamilyIssuer(qr.der + Data([0]), host: qr.host)) == nil)
        let leaf = try bytes("family-0.der")
        precondition((try? FamilyIssuer(leaf, host: qr.host)) == nil)
        try FamilyIssuer.checkLeaf(leaf, host: qr.host)
        precondition((try? FamilyIssuer.checkLeaf(leaf, host: "192.168.1.13")) == nil)
        precondition((try? FamilyIssuer.checkLeaf(qr.der, host: qr.host)) == nil)
        for size in 0..<qr.der.count {
            precondition((try? FamilyIssuer(qr.der.prefix(size), host: qr.host)) == nil)
        }
        for forbidden: [UInt8] in [[48,6,1,1,255,2,1,0], [3,2,1,6], [135,8,192,168,1,12,255,255,255,255]] {
            var broken = qr.der
            guard let index = broken.range(of: Data(forbidden))?.upperBound else { fatalError("fixture") }
            broken[index - 1] ^= 1
            precondition((try? FamilyIssuer(broken, host: qr.host)) == nil)
        }
        print("iOS KOT1 and strict DER contracts passed")
        #if canImport(Security)
        let pin = try FamilyTLS(qr)
        var corrupted = qr.der
        corrupted[corrupted.count - 1] ^= 1
        let forged = try FamilyQR(card.replacingOccurrences(of: base64, with: corrupted.base64EncodedString()))
        precondition((try? FamilyTLS(forged)) == nil)
        func trust(_ leaf: Data, issuer: Data) -> SecTrust {
            let chain = [SecCertificateCreateWithData(nil, leaf as CFData)!,
                         SecCertificateCreateWithData(nil, issuer as CFData)!]
            var trust: SecTrust?
            precondition(SecTrustCreateWithCertificates(chain as CFArray, SecPolicyCreateBasicX509(), &trust) == errSecSuccess)
            return trust!
        }
        precondition(pin.accepts(trust(leaf, issuer: qr.der), host: qr.host, port: qr.port))
        precondition(!pin.accepts(trust(leaf, issuer: qr.der), host: qr.host, port: qr.port + 1))
        precondition(!pin.accepts(trust(leaf, issuer: qr.der), host: "192.168.1.13", port: qr.port))
        let other = try FamilyQR(raw("other.qr")), rotated = try bytes("other-0.der")
        precondition(!pin.accepts(trust(rotated, issuer: other.der), host: qr.host, port: qr.port))
        let future = try bytes("family-1.der")
        precondition(!pin.accepts(trust(future, issuer: qr.der), host: qr.host, port: qr.port))
        let later = trust(future, issuer: qr.der)
        precondition(SecTrustSetVerifyDate(later, Date().addingTimeInterval(310 * 86400) as CFDate) == errSecSuccess)
        precondition(pin.accepts(later, host: qr.host, port: qr.port))
        print("iOS private SSL issuer, origin, rotation and validity contracts passed")
        #endif
    }
}
