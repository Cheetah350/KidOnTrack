import Foundation

/// KOT1 is a transport envelope, never a URL. Only the invitation fragment
/// reaches the signed document. The health probe receives neither the token nor the CA.
struct FamilyQR {
    enum Failure: Error { case invalid }
    let origin: String
    let host: String
    let port: Int
    let der: Data
    let invitation: URL

    init(_ raw: String) throws {
        guard raw.utf8.count <= 3072, raw.utf8.allSatisfy({ (33...126).contains($0) }) else { throw Failure.invalid }
        let fields = raw.split(separator: "|", omittingEmptySubsequences: false)
        guard fields.count == 4, fields[0] == "KOT1",
              let url = URL(string: String(fields[1])), let host = url.host, PrivateOrigin.privateIPv4(host),
              let port = url.port, (1024...65535).contains(port), fields[1] == "https://\(host):\(port)",
              let der = Data(base64Encoded: String(fields[2])), (1...2048).contains(der.count),
              der.base64EncodedString() == fields[2],
              fields[3].isEmpty || (fields[3].utf8.count == 43 && fields[3].utf8.allSatisfy({
                (65...90).contains($0) || (97...122).contains($0) || (48...57).contains($0) || $0 == 45 || $0 == 95
              })),
              let invitation = PrivateOrigin.invitation(String(fields[1]) + "/" +
                (fields[3].isEmpty ? "" : "#pair=" + fields[3])) else { throw Failure.invalid }
        self.origin = String(fields[1])
        self.host = host
        self.port = port
        self.der = der
        self.invitation = invitation
    }
}

/// A bounded reader for the server's one fixed DER issuer profile. Security
/// verifies the signature and the live SSL chain independently.
struct FamilyIssuer {
    private struct Reader {
        var rest: ArraySlice<UInt8>
        init(_ bytes: [UInt8]) { rest = bytes[...] }
        mutating func take(_ tag: UInt8, encoded: Bool = false) throws -> [UInt8] {
            let start = rest
            guard rest.popFirst() == tag, let first = rest.popFirst() else { throw FamilyQR.Failure.invalid }
            let length: Int
            switch first {
            case 0...127: length = Int(first)
            case 129:
                guard let n = rest.popFirst(), n >= 128 else { throw FamilyQR.Failure.invalid }
                length = Int(n)
            case 130:
                guard let hi = rest.popFirst(), hi > 0, let lo = rest.popFirst() else { throw FamilyQR.Failure.invalid }
                length = Int(hi) * 256 + Int(lo)
            default: throw FamilyQR.Failure.invalid
            }
            guard length <= rest.count else { throw FamilyQR.Failure.invalid }
            let body = rest.prefix(length)
            rest = rest.dropFirst(length)
            return Array(encoded ? start.prefix(start.count - rest.count) : body)
        }
        mutating func date() throws -> Date {
            let utc = rest.first == 0x17
            let raw = try take(utc ? 0x17 : 0x18)
            guard raw.count == (utc ? 13 : 15), raw.last == 90,
                  raw.dropLast().allSatisfy({ (48...57).contains($0) }) else { throw FamilyQR.Failure.invalid }
            let long = (utc ? (raw[0] >= 53 ? "19" : "20") : "") + String(decoding: raw, as: UTF8.self)
            let formatter = DateFormatter()
            formatter.locale = Locale(identifier: "en_US_POSIX")
            formatter.timeZone = TimeZone(secondsFromGMT: 0)
            formatter.dateFormat = "yyyyMMddHHmmss'Z'"
            guard let date = formatter.date(from: long), formatter.string(from: date) == long else { throw FamilyQR.Failure.invalid }
            return date
        }
    }

    /// Require one exact IP SAN. Do not rely on any platform fallback to a
    /// common name, or on name constraints being applied to trust anchors.
    static func checkLeaf(_ der: Data, host: String) throws {
        guard der.count <= 8192, PrivateOrigin.privateIPv4(host) else { throw FamilyQR.Failure.invalid }
        var input = Reader(Array(der))
        var certificate = Reader(try input.take(0x30))
        var tbs = Reader(try certificate.take(0x30))
        guard input.rest.isEmpty, try tbs.take(0xa0) == [2,1,2] else { throw FamilyQR.Failure.invalid }
        _ = try tbs.take(2) // serial
        for _ in 0..<5 { _ = try tbs.take(0x30) } // algorithm, issuer, validity, subject and public key
        var extensions = Reader(try tbs.take(0xa3))
        var sequence = Reader(try extensions.take(0x30))
        guard tbs.rest.isEmpty, extensions.rest.isEmpty else { throw FamilyQR.Failure.invalid }
        var found = false
        let expected: [UInt8] = [48,6,135,4] + host.split(separator: ".").compactMap { UInt8($0) }
        while !sequence.rest.isEmpty {
            var ext = Reader(try sequence.take(0x30))
            guard try ext.take(6) == [85,29,17] else { continue }
            if ext.rest.first == 1 { _ = try ext.take(1) }
            guard !found, try ext.take(4) == expected, ext.rest.isEmpty else { throw FamilyQR.Failure.invalid }
            found = true
        }
        guard found else { throw FamilyQR.Failure.invalid }
    }

    let signed: Data
    let signature: Data
    let expires: Date

    init(_ der: Data, host: String, now: Date = Date()) throws {
        guard der.count <= 2048, PrivateOrigin.privateIPv4(host) else { throw FamilyQR.Failure.invalid }
        var input = Reader(Array(der))
        var certificate = Reader(try input.take(0x30))
        let encoded = try certificate.take(0x30, encoded: true)
        let ecdsaSHA256: [UInt8] = [6,8,42,134,72,206,61,4,3,2]
        guard input.rest.isEmpty, try certificate.take(0x30) == ecdsaSHA256 else { throw FamilyQR.Failure.invalid }
        let signature = try certificate.take(3)
        guard signature.first == 0, certificate.rest.isEmpty else { throw FamilyQR.Failure.invalid }
        var wrapped = Reader(encoded)
        var tbs = Reader(try wrapped.take(0x30))
        guard try tbs.take(0xa0) == [2,1,2], (1...20).contains(try tbs.take(2).count),
              try tbs.take(0x30) == ecdsaSHA256 else { throw FamilyQR.Failure.invalid }
        let issuer = try tbs.take(0x30)
        var validity = Reader(try tbs.take(0x30))
        let start = try validity.date(), end = try validity.date()
        guard start <= now, now < end, validity.rest.isEmpty,
              !issuer.isEmpty, try tbs.take(0x30) == issuer else { throw FamilyQR.Failure.invalid }
        var spki = Reader(try tbs.take(0x30))
        // id-ecPublicKey + prime256v1, uncompressed point.
        guard try spki.take(0x30) == [6,7,42,134,72,206,61,2,1,6,8,42,134,72,206,61,3,1,7] else { throw FamilyQR.Failure.invalid }
        let key = try spki.take(3)
        guard key.count == 66, key.starts(with: [0,4]), spki.rest.isEmpty else { throw FamilyQR.Failure.invalid }
        var extensions = Reader(try tbs.take(0xa3))
        var sequence = Reader(try extensions.take(0x30))
        guard tbs.rest.isEmpty, extensions.rest.isEmpty else { throw FamilyQR.Failure.invalid }
        var seen = Set<UInt8>()
        let address = host.split(separator: ".").compactMap { UInt8($0) }
        while !sequence.rest.isEmpty {
            var ext = Reader(try sequence.take(0x30))
            let oid = try ext.take(6)
            guard oid.count == 3, oid.starts(with: [85,29]), seen.insert(oid[2]).inserted else { throw FamilyQR.Failure.invalid }
            if oid[2] != 14 {
                guard try ext.take(1) == [255] else { throw FamilyQR.Failure.invalid }
            }
            let value = try ext.take(4)
            guard ext.rest.isEmpty else { throw FamilyQR.Failure.invalid }
            switch oid[2] {
            case 19: guard value == [48,6,1,1,255,2,1,0] else { throw FamilyQR.Failure.invalid } // CA, pathLen 0
            case 15: guard value == [3,2,1,6] else { throw FamilyQR.Failure.invalid } // keyCertSign + cRLSign
            case 30: // Exactly one permitted iPAddress, the selected host /32.
                let permitted: [UInt8] = [48,14,160,12,48,10,135,8] + address + [255,255,255,255]
                guard value == permitted else { throw FamilyQR.Failure.invalid }
            case 14: guard value.count == 22, value.starts(with: [4,20]) else { throw FamilyQR.Failure.invalid }
            default: throw FamilyQR.Failure.invalid
            }
        }
        guard seen == [19,15,30,14] else { throw FamilyQR.Failure.invalid }
        self.signed = Data(encoded)
        self.signature = Data(signature.dropFirst())
        self.expires = end
    }
}
