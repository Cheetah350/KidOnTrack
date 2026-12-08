import Foundation
import CoreFoundation

/// Shared iOS route/cookie grammar. No network or WebKit dependency.
enum NativeShellPolicy {
    enum Rejected: Error { case request, response, session }
    static let scheme = "kot-shell"
    static let cookieName = "myroutine_session"
    static let maxRequest = 7_100_000
    static let maxResponse = 16 * 1024 * 1024
    static let csp = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"

    struct DocumentState {
        private(set) var epoch = 0
        private(set) var committed = false
        private(set) var storageReady = false
        mutating func navigationStarted() { epoch += 1; committed = false; storageReady = false }
        mutating func navigationCommitted() { committed = true }
        mutating func markStorageReady() { if committed { storageReady = true } }
        mutating func invalidateRequests() { epoch += 1 }
        func canDispatch(_ requestedEpoch: Int) -> Bool {
            committed && storageReady && epoch == requestedEpoch
        }
    }
    enum Authentication: String, CaseIterable {
        case login, pairing, logout
        static func route(method: String, path: String) -> Self? {
            guard method == "POST" else { return nil }
            switch path {
            case "/api/login": return .login
            case "/api/pairing/redeem": return .pairing
            case "/api/logout": return .logout
            default: return nil
            }
        }
        func canReserve(active: Int, mutations: Int) -> Bool {
            guard active >= 0, mutations >= 0, mutations <= active else { return false }
            // Authentication may wait for already admitted reads. Only logout
            // may also wait for mutations from the departing account.
            return self == .logout || mutations == 0
        }
    }
    // Called only after the runtime reserves the authentication transition.
    // Existing requests may finish, but no new requests may be admitted.
    @MainActor static func drainForAuthentication(current: () -> Bool, active: () -> Int,
                                                 timeout: Duration = .seconds(15)) async throws {
        let clock = ContinuousClock(), deadline = clock.now.advanced(by: timeout)
        while true {
            try Task.checkCancellation()
            guard current(), clock.now < deadline else { throw Rejected.request }
            if active() == 0 { return }
            try await clock.sleep(for: .milliseconds(50))
        }
    }
    enum BridgeMessage: Equatable {
        case storageReady
        case backupExport(userID: Int)
        case cancelBackup
        case fetch(target: String, method: String, csrf: Bool, payload: Data?)
    }
    static func bridgeMessage(_ raw: Any) throws -> BridgeMessage {
        guard let fields = raw as? [String: Any], let kind = fields["kind"] as? String else { throw Rejected.request }
        if kind == "storageReady" {
            guard Set(fields.keys) == ["kind"] else { throw Rejected.request }
            return .storageReady
        }
        if kind == "cancelBackup" {
            guard Set(fields.keys) == ["kind"] else { throw Rejected.request }
            return .cancelBackup
        }
        if kind == "backupExport" {
            guard Set(fields.keys) == ["kind", "userId"],
                  let n = fields["userId"] as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(),
                  n.doubleValue.isFinite, n.doubleValue.rounded(.towardZero) == n.doubleValue,
                  n.doubleValue >= 1, n.doubleValue <= 9_007_199_254_740_991 else { throw Rejected.request }
            return .backupExport(userID: Int(n.doubleValue))
        }
        guard kind == "fetch", Set(fields.keys) == ["kind", "target", "method", "csrf", "body"],
              let target = fields["target"] as? String, target.utf8.count <= 16_384,
              let method = fields["method"] as? String,
              let flag = fields["csrf"] as? NSNumber, CFGetTypeID(flag) == CFBooleanGetTypeID() else { throw Rejected.request }
        let payload: Data?
        if let text = fields["body"] as? String {
            guard text.utf8.count <= maxRequest else { throw Rejected.request }
            payload = Data(text.utf8)
        } else if fields["body"] is NSNull { payload = nil }
        else { throw Rejected.request }
        return .fetch(target: target, method: method, csrf: flag.boolValue, payload: payload)
    }
    static func target(_ url: URL, host: String) -> String? {
        guard let c = URLComponents(url: url, resolvingAgainstBaseURL: false), c.scheme == scheme,
              c.host == host, c.user == nil, c.password == nil, c.port == nil else { return nil }
        let path = c.percentEncodedPath.isEmpty ? "/" : c.percentEncodedPath
        return path + (c.percentEncodedQuery.map { "?" + $0 } ?? "")
    }
    static func document(_ url: URL, host: String) -> Bool {
        guard let t = target(url, host: host) else { return false }
        return t == "/" || t == "/calendar-oauth" || t.hasPrefix("/calendar-oauth?")
    }
    static func asset(_ target: String) -> String? {
        if target == "/calendar-oauth" || target.hasPrefix("/calendar-oauth?") { return "/static/calendar-oauth.html" }
        return ShellPackageMetadata.safeURL(target) ? target : nil
    }
    static func apiURL(origin: String, target: String, method: String, body: Data?, csrf: Bool) throws -> URL {
        guard ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"].contains(method),
              target.utf8.count <= 16_384, target.hasPrefix("/api/"), !target.contains("#"),
              !target.contains("\\"), target.utf8.allSatisfy({ (33...126).contains($0) }),
              let base = URL(string: origin), PrivateOrigin.from(base) == origin,
              let url = URL(string: origin + target), PrivateOrigin.from(url) == origin,
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { throw Rejected.request }
        let path = String(target.split(separator: "?", maxSplits: 1, omittingEmptySubsequences: false)[0])
        guard parts.percentEncodedPath == path, path.range(of: #"\A/api/[A-Za-z0-9._~/-]+\z"#, options: .regularExpression) != nil,
              path.dropFirst(5).split(separator: "/", omittingEmptySubsequences: false).allSatisfy({ !$0.isEmpty && $0 != "." && $0 != ".." }),
              parts.percentEncodedFragment == nil else { throw Rejected.request }
        if ["GET", "HEAD", "DELETE"].contains(method), body != nil { throw Rejected.request }
        if !["GET", "HEAD"].contains(method), !csrf { throw Rejected.request }
        if let body {
            let limit = ["/api/family/import/preview", "/api/planner/import/confirm"].contains(path) ? maxRequest : 1_000_000
            guard body.count <= limit, (try? JSONSerialization.jsonObject(with: body, options: [.fragmentsAllowed])) != nil else { throw Rejected.request }
        }
        return url
    }
    struct Session: Codable, Equatable {
        let value: String
        let expires: Date
        static func validToken(_ value: String) -> Bool {
            value.range(of: #"\A[A-Za-z0-9_-]{43,128}\z"#, options: .regularExpression) != nil
        }
        func valid(at now: Date) -> Bool { Self.validToken(value) && expires > now }
    }
    enum CookieChange: Equatable { case unchanged, clear, replace(Session) }
    /// Accept only the server's one host-only HttpOnly/Secure/Strict cookie.
    /// Never expose Set-Cookie or the bearer value to the document.
    static func cookie(_ raw: String?, now: Date) throws -> CookieChange {
        guard let raw else { return .unchanged }
        guard raw.utf8.count <= 2048, raw.utf8.allSatisfy({ (32...126).contains($0) }) else { throw Rejected.session }
        let fields = raw.split(separator: ";", omittingEmptySubsequences: false).map { $0.trimmingCharacters(in: .whitespaces) }
        guard let first = fields.first, first.hasPrefix(cookieName + "=") else { throw Rejected.session }
        var value = String(first.dropFirst(cookieName.count + 1))
        if value == "\"\"" { value = "" }
        var attrs: [String: String] = [:]
        for field in fields.dropFirst() {
            let pair = field.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
            let key = pair[0].lowercased()
            guard !key.isEmpty, attrs[key] == nil else { throw Rejected.session }
            attrs[key] = pair.count == 2 ? String(pair[1]) : ""
        }
        guard attrs["domain"] == nil, attrs["path"] == "/", attrs["secure"] == "", attrs["httponly"] == "",
              attrs["samesite"]?.lowercased() == "strict", let age = attrs["max-age"].flatMap(Int.init),
              Set(attrs.keys).isSubset(of: ["path", "secure", "httponly", "samesite", "max-age", "expires"]) else { throw Rejected.session }
        if age <= 0 { guard value.isEmpty || Session.validToken(value) else { throw Rejected.session }; return .clear }
        guard age <= 10 * 366 * 86400, Session.validToken(value) else { throw Rejected.session }
        return .replace(Session(value: value, expires: now.addingTimeInterval(Double(age))))
    }
    static func responseType(method: String, status: Int, type: String?, bytes: Int) throws -> String {
        let value = type ?? "application/octet-stream"
        guard (200...599).contains(status), !(300...399).contains(status),
              (0...maxResponse).contains(bytes),
              !(method == "HEAD" || status == 204 || status == 205) || bytes == 0,
              (1...256).contains(value.utf8.count), value.utf8.allSatisfy({ (32...126).contains($0) }) else { throw Rejected.response }
        return value
    }
    static func mime(_ target: String) -> String {
        let path = target.components(separatedBy: "?")[0]
        if path == "/" || path.hasSuffix(".html") { return "text/html; charset=utf-8" }
        if path == "/manifest.webmanifest" { return "application/manifest+json" }
        switch (path as NSString).pathExtension {
        case "js", "mjs": return "text/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "json": return "application/json"
        case "svg": return "image/svg+xml"
        case "png": return "image/png"
        case "wasm": return "application/wasm"
        case "txt": return "text/plain; charset=utf-8"
        default: return "application/octet-stream"
        }
    }
}
