import Foundation

enum PrivateOrigin {
    static func from(_ url: URL) -> String? {
        guard let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
              parts.scheme?.lowercased() == "https",
              let host = parts.host?.lowercased(), !host.isEmpty, !host.contains(":"),
              parts.user == nil, parts.password == nil else {
            return nil
        }
        if let port = parts.port, port != 443 {
            return (1...65535).contains(port) ? "https://\(host):\(port)" : nil
        }
        return "https://\(host)"
    }

    static func privateIPv4(_ host: String) -> Bool {
        let parts = host.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 4 else { return false }
        let numbers = parts.compactMap { part -> Int? in
            guard let n = Int(part), (0...255).contains(n), String(n) == part else { return nil }
            return n
        }
        guard numbers.count == 4 else { return false }
        return numbers[0] == 10 || (numbers[0] == 172 && (16...31).contains(numbers[1]))
            || (numbers[0] == 192 && numbers[1] == 168)
    }

    static func discoveryHint(_ raw: String, resolved: String, port: Int) -> String? {
        guard raw.utf8.count <= 240, privateIPv4(resolved), (1...65535).contains(port),
              let url = invitation(raw), url.fragment == nil,
              (url.port ?? 443) == port, let host = url.host?.lowercased() else { return nil }
        if privateIPv4(host) {
            guard host == resolved else { return nil }
        } else {
            guard host.hasSuffix(".local") || host.hasSuffix(".home.arpa") else { return nil }
        }
        return from(url)
    }

    static func health(_ invitation: URL) -> URL? {
        guard let origin = from(invitation) else { return nil }
        return URL(string: origin + "/api/health")
    }

    static func invitation(_ raw: String) -> URL? {
        guard let url = URL(string: raw.trimmingCharacters(in: .whitespacesAndNewlines)),
              let origin = from(url),
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
              parts.percentEncodedPath.isEmpty || parts.percentEncodedPath == "/",
              parts.percentEncodedQuery == nil else {
            return nil
        }
        guard let fragment = parts.percentEncodedFragment else {
            return URL(string: origin + "/")
        }
        guard fragment.range(of: #"\Apair=[A-Za-z0-9_-]{43}\z"#, options: .regularExpression) != nil else {
            return nil
        }
        return URL(string: origin + "/#" + fragment)
    }
}

enum NativeWebFailure: Equatable {
    case connection, tls, http, renderer, nativeShell, profile

    static func classify(_ error: Error) -> NativeWebFailure? {
        let value = error as NSError
        guard value.domain == NSURLErrorDomain else { return .connection }
        switch URLError.Code(rawValue: value.code) {
        case .cancelled: return nil
        case .secureConnectionFailed, .serverCertificateHasBadDate, .serverCertificateUntrusted,
             .serverCertificateHasUnknownRoot, .serverCertificateNotYetValid,
             .clientCertificateRejected, .clientCertificateRequired: return .tls
        default: return .connection
        }
    }

    static func httpStatus(_ status: Int) -> NativeWebFailure? {
        (400...599).contains(status) ? .http : nil
    }
}
