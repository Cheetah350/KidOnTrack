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
