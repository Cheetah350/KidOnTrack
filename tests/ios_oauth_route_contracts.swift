import Foundation

@main struct Contracts {
    static func main() {
        let origin = "https://family.home.arpa:8443"
        let query = "?client_id=fixture&response_type=code&redirect_uri=https%3A%2F%2Ffamily.home.arpa%3A8443%2Fcalendar-oauth&scope=calendar+read&state=n_" + String(repeating: "a", count: 43) + "&code_challenge=" + String(repeating: "b", count: 43) + "&code_challenge_method=S256"
        let google = "https://accounts.google.com/o/oauth2/v2/auth" + query + "&prompt=consent&access_type=offline"
        let outlook = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize" + query + "&prompt=select_account&response_mode=query"
        func allowed(_ raw: String) -> Bool { URL(string: raw).map { NativeOAuthRoute.allows(origin: origin, url: $0) } ?? false }
        precondition(allowed(google) && allowed(outlook))
        let invalid = [google.replacingOccurrences(of: "https://", with: "http://"), google.replacingOccurrences(of: "accounts.google.com/", with: "accounts.google.com.evil.invalid/"), google.replacingOccurrences(of: "accounts.google.com/", with: "user@accounts.google.com/"), google.replacingOccurrences(of: "accounts.google.com/", with: "accounts.google.com:443/"), google.replacingOccurrences(of: "/o/oauth2/v2/auth", with: "/o/oauth2/v2/other"), google.replacingOccurrences(of: "family.home.arpa", with: "other.home.arpa"), google + "&state=n_" + String(repeating: "a", count: 43), google + "&unknown=x", google + "#fragment", google.replacingOccurrences(of: "state=n_", with: "state="), google.replacingOccurrences(of: "method=S256", with: "method=plain"), google.replacingOccurrences(of: "scope=calendar+read", with: "scope=%0a"), outlook.replacingOccurrences(of: "response_mode=query", with: "response_mode=form_post")]
        for value in invalid { precondition(!allowed(value), value) }
        print("Native OAuth route: \(2 + invalid.count) contracts PASS")
    }
}
