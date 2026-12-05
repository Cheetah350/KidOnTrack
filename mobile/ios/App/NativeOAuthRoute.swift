import Foundation

/// The external browser is not a trusted renderer. Only the exact OAuth
/// provider endpoint and callback to the configured HTTPS origin may open.
enum NativeOAuthRoute {
    static func allows(origin: String, url: URL) -> Bool {
        guard url.absoluteString.utf8.count <= 8192,
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
              parts.scheme == "https", parts.user == nil, parts.password == nil, parts.port == nil,
              parts.percentEncodedFragment == nil, let query = parts.percentEncodedQuery else { return false }
        let google = parts.host == "accounts.google.com" && parts.percentEncodedPath == "/o/oauth2/v2/auth"
        let outlook = parts.host == "login.microsoftonline.com" && parts.percentEncodedPath == "/common/oauth2/v2.0/authorize"
        guard google || outlook else { return false }
        var fields: [String: String] = [:]
        for item in query.split(separator: "&", omittingEmptySubsequences: false) {
            let pair = item.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
            guard pair.count == 2, !pair[0].isEmpty,
                  let value = pair[1].replacingOccurrences(of: "+", with: " ").removingPercentEncoding,
                  !value.isEmpty, value.utf8.count <= 4096, value.utf8.allSatisfy({ (32...126).contains($0) }),
                  fields.updateValue(value, forKey: String(pair[0])) == nil else { return false }
        }
        let expected: Set<String> = ["client_id", "response_type", "redirect_uri", "scope", "state", "code_challenge", "code_challenge_method", "prompt", google ? "access_type" : "response_mode"]
        guard Set(fields.keys) == expected, fields["response_type"] == "code",
              fields["redirect_uri"] == origin + "/calendar-oauth", fields["code_challenge_method"] == "S256",
              fields["state"]?.range(of: #"\An_[A-Za-z0-9_-]{43}\z"#, options: .regularExpression) != nil,
              fields["code_challenge"]?.range(of: #"\A[A-Za-z0-9_-]{43}\z"#, options: .regularExpression) != nil else { return false }
        return google ? fields["access_type"] == "offline" && fields["prompt"] == "consent"
                      : fields["response_mode"] == "query" && fields["prompt"] == "select_account"
    }
}
