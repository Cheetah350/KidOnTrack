import Foundation
import CryptoKit
import Security
import WebKit
#if DEBUG && targetEnvironment(simulator)
import OSLog
#endif

// Value-free startup breadcrumbs for the disposable Debug simulator only.
// Never log document URLs, invitation fragments, cookie values or family data.
enum NativeShellStartupTrace {
    static func record(_ event: String) {
        #if DEBUG && targetEnvironment(simulator)
        Logger(subsystem: "org.kidontrack.app", category: "signed-startup").notice("\(event, privacy: .public)")
        #endif
    }
}

/// Build-time authorization is part of the signed app, not family-server input.
struct NativeShellAuthorization {
    let key: Data
    let pin: String
    let bundle: String

    static func read() throws -> NativeShellAuthorization? {
        let values = ["KotShellKey", "KotShellPin", "KotShellBundle"].map { Bundle.main.object(forInfoDictionaryKey: $0) as? String ?? "" }
        if values.allSatisfy({ $0.isEmpty }) { return nil }
        guard values.allSatisfy(ShellPackageMetadata.hex64) else { throw NativeShellPolicy.Rejected.session }
        let hex = Array(values[0].utf8)
        func digit(_ b: UInt8) -> UInt8 { b < 58 ? b - 48 : b - 87 }
        let key = Data(stride(from: 0, to: 64, by: 2).map { digit(hex[$0]) * 16 + digit(hex[$0+1]) })
        guard NativeShellRuntime.digest(key) == values[1] else { throw NativeShellPolicy.Rejected.session }
        return NativeShellAuthorization(key: key, pin: values[1], bundle: values[2])
    }
}

enum NativeShellRuntime {
    static func digest(_ bytes: Data) -> String { SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined() }
    static func host(_ origin: String) -> String {
        let hash = digest(Data(origin.utf8))
        return String(hash.prefix(32)) + "." + String(hash.suffix(32))
    }
    private static func ensureDirectory(_ url: URL) throws {
        let fm = FileManager.default
        do { try fm.createDirectory(at: url, withIntermediateDirectories: false) }
        catch let error as NSError where error.domain == NSCocoaErrorDomain && error.code == NSFileWriteFileExistsError { }
        let attrs = try fm.attributesOfItem(atPath: url.path)
        guard attrs[.type] as? FileAttributeType == .typeDirectory else { throw NativeShellPolicy.Rejected.session }
    }
    static func localURL(origin: String, invitation: URL? = nil) -> URL? {
        var parts = URLComponents()
        parts.scheme = NativeShellPolicy.scheme
        parts.host = host(origin)
        parts.path = "/"
        parts.fragment = invitation?.fragment
        return parts.url
    }
    static func privateDirectory() throws -> URL {
        let fm = FileManager.default
        let support = try fm.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        var root = support.appendingPathComponent("NativeShell", isDirectory: true)
        try ensureDirectory(root)
        var values = URLResourceValues(); values.isExcludedFromBackup = true
        try root.setResourceValues(values)
        return root
    }
    @MainActor private static var profilePreparing = false

    @MainActor static func prepareProfile(signed: Bool, origin: String, erasing: Bool, recovery: NativeProfileMigration.Recovery? = nil) async throws -> String? {
        guard !profilePreparing else { throw NativeShellPolicy.Rejected.session }
        profilePreparing = true
        defer { profilePreparing = false }
        let root = try privateDirectory()
        if let existing = try NativeProfileJournal.marker(root) {
            guard signed else { throw NativeShellPolicy.Rejected.session }
            // A crash after marker publication but before cleanup is harmless;
            // the provisional record is never an active shell credential.
            if !origin.isEmpty { try NativeShellVault.writeRecovery(nil, profile: existing, origin: origin) }
            return existing
        }
        if !signed {
            guard try !NativeProfileJournal.hasPending(root) else { throw NativeShellPolicy.Rejected.session }
            return nil
        }
        guard !erasing else { throw NativeShellPolicy.Rejected.session }
        if !origin.isEmpty {
            let originHash = digest(Data(origin.utf8))
            let id = try NativeProfileJournal.pending(root, originHash: originHash)
            try await NativeProfileMigration.migrate(origin: origin, profile: id, recovery: recovery)
            guard UserDefaults.standard.string(forKey: "origin") == origin,
                  !UserDefaults.standard.bool(forKey: "erasing") else { throw NativeShellPolicy.Rejected.session }
            try NativeProfileJournal.commit(root, profile: id, originHash: originHash)
            try NativeShellVault.writeRecovery(nil, profile: id, origin: origin)
            return id
        }
        guard try !NativeProfileJournal.hasPending(root) else { throw NativeShellPolicy.Rejected.session }
        let records: [WKWebsiteDataRecord] = await withCheckedContinuation { continuation in
            WKWebsiteDataStore.default().fetchDataRecords(ofTypes: WKWebsiteDataStore.allWebsiteDataTypes()) { continuation.resume(returning: $0) }
        }
        guard records.isEmpty, (UserDefaults.standard.string(forKey: "origin") ?? "").isEmpty,
              !UserDefaults.standard.bool(forKey: "erasing") else { throw NativeShellPolicy.Rejected.session }
        let id = UUID().uuidString.lowercased()
        try NativeProfileJournal.commit(root, profile: id)
        return id
    }
    static func load(_ pins: NativeShellAuthorization) throws -> VerifiedShellStore.LoadedShell {
        let fm = FileManager.default, directory = try privateDirectory().appendingPathComponent("generations", isDirectory: true)
        try ensureDirectory(directory)
        let store = try VerifiedShellStore(privateDirectory: directory)
        if let loaded = try? store.load(rawKey: pins.key, expectedKey: pins.pin, expectedBundle: pins.bundle) { return loaded }
        let name: String
        if let found = try? store.findVerifiedGeneration(rawKey: pins.key, expectedKey: pins.pin, expectedBundle: pins.bundle) { name = found }
        else {
            guard let entries = fm.enumerator(at: directory, includingPropertiesForKeys: [], options: [.skipsSubdirectoryDescendants]) else { throw NativeShellPolicy.Rejected.session }
            var count = 0, matching = 0
            for case let entry as URL in entries {
                count += 1
                if entry.lastPathComponent.hasPrefix(pins.bundle + "-") { matching += 1 }
                guard count <= 60, matching < 4 else { throw NativeShellPolicy.Rejected.session }
            }
            guard let candidate = Bundle.main.resourceURL?.appendingPathComponent("kot-shell", isDirectory: true) else { throw NativeShellPolicy.Rejected.session }
            name = try store.install(candidate, rawKey: pins.key, expectedKey: pins.pin, expectedBundle: pins.bundle)
        }
        try store.select(name, rawKey: pins.key, expectedKey: pins.pin, expectedBundle: pins.bundle)
        return try store.load(rawKey: pins.key, expectedKey: pins.pin, expectedBundle: pins.bundle)
    }
}

/// Separate native cookie vault. No token is returned through a JS bridge.
enum NativeShellVault {
    private static func query(profile: String, origin: String, recovery: Bool = false) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: recovery ? "org.kidontrack.native-shell.recovery.v1" : "org.kidontrack.native-shell.session.v1",
         kSecAttrAccount as String: profile + ":" + NativeShellRuntime.host(origin)]
    }
    private static func readData(profile: String, origin: String, recovery: Bool = false) throws -> Data? {
        var q = query(profile: profile, origin: origin, recovery: recovery)
        q[kSecReturnData as String] = true; q[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(q as CFDictionary, &result)
        NativeShellStartupTrace.record("vault-read \(status)")
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data, data.count <= 1024 else { throw NativeShellPolicy.Rejected.session }
        return data
    }
    static func read(profile: String, origin: String) throws -> NativeShellPolicy.Session? {
        guard let data = try readData(profile: profile, origin: origin) else { return nil }
        let value = try JSONDecoder().decode(NativeShellPolicy.Session.self, from: data)
        guard NativeShellPolicy.Session.validToken(value.value) else { throw NativeShellPolicy.Rejected.session }
        return value.valid(at: Date()) ? value : nil
    }
    static func readRecovery(profile: String, origin: String) throws -> NativeRecoveryRecord? {
        guard let data = try readData(profile: profile, origin: origin, recovery: true) else { return nil }
        let record = try JSONDecoder().decode(NativeRecoveryRecord.self, from: data)
        guard record.validBinding(profile: profile, originHash: NativeShellRuntime.digest(Data(origin.utf8))) else {
            throw NativeShellPolicy.Rejected.session
        }
        return record
    }
    static func writeRecovery(_ value: NativeRecoveryRecord?, profile: String, origin: String) throws {
        if let value, !value.validBinding(profile: profile, originHash: NativeShellRuntime.digest(Data(origin.utf8))) {
            throw NativeShellPolicy.Rejected.session
        }
        try writeData(value.map { try JSONEncoder().encode($0) }, profile: profile, origin: origin, recovery: true)
    }
    static func write(_ value: NativeShellPolicy.Session?, profile: String, origin: String) throws {
        try writeData(value.map { try JSONEncoder().encode($0) }, profile: profile, origin: origin)
    }
    private static func writeData(_ data: Data?, profile: String, origin: String, recovery: Bool = false) throws {
        let q = query(profile: profile, origin: origin, recovery: recovery)
        guard let data else {
            let status = SecItemDelete(q as CFDictionary)
            guard status == errSecSuccess || status == errSecItemNotFound else { throw NativeShellPolicy.Rejected.session }
            return
        }
        guard data.count <= 1024 else { throw NativeShellPolicy.Rejected.session }
        let status = SecItemUpdate(q as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        if status == errSecSuccess { return }
        guard status == errSecItemNotFound else { throw NativeShellPolicy.Rejected.session }
        var insert = q
        insert[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        insert[kSecValueData as String] = data
        guard SecItemAdd(insert as CFDictionary, nil) == errSecSuccess else { throw NativeShellPolicy.Rejected.session }
    }
}

private final class NativeShellNoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}

/// Signed scheme handler and scoped HTTPS transport. Only the main frame of
/// the verified local document may request API calls; native TLS stays default.
@MainActor final class NativeShellWeb: NSObject, WKURLSchemeHandler, WKScriptMessageHandlerWithReply {
    private static weak var current: NativeShellWeb?
    private let shell: VerifiedShellStore.LoadedShell
    private let profile: String
    private let origin: String
    private let host: String
    private let session: URLSession
    private var cookie: NativeShellPolicy.Session?
    private var active = true, changing = false
    private var documentState = NativeShellPolicy.DocumentState()
    private let backup = NativeBackupExporter()
    private var inFlight = 0, inFlightMutations = 0
    private var tasks: [ObjectIdentifier: WKURLSchemeTask] = [:]

    init(shell: VerifiedShellStore.LoadedShell, profile: String, origin: String) throws {
        self.shell = shell; self.profile = profile; self.origin = origin; self.host = NativeShellRuntime.host(origin)
        self.cookie = try NativeShellVault.read(profile: profile, origin: origin)
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false; config.httpCookieStorage = nil; config.urlCredentialStorage = nil
        config.urlCache = nil; config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.timeoutIntervalForRequest = 8; config.timeoutIntervalForResource = 20; config.waitsForConnectivity = false
        config.httpMaximumConnectionsPerHost = 4
        session = URLSession(configuration: config, delegate: NativeShellNoRedirect(), delegateQueue: nil)
        super.init()
        Self.current?.detach(); Self.current = self
        NativeShellStartupTrace.record("transport-created")
    }
    func navigationStarted() { documentState.navigationStarted(); backup.cancel(); NativeShellStartupTrace.record("navigation-started") }
    func navigationCommitted() { if active { documentState.navigationCommitted(); NativeShellStartupTrace.record("navigation-committed") } }
    func detach() { active = false; navigationStarted(); tasks.removeAll(); session.invalidateAndCancel() }
    static func erase(profile: String, origin: String) throws {
        current?.detach(); current = nil
        try NativeShellVault.writeRecovery(nil, profile: profile, origin: origin)
        try NativeShellVault.write(nil, profile: profile, origin: origin)
    }
    private var allowed: Bool {
        active && Self.current === self && !UserDefaults.standard.bool(forKey: "erasing") && UserDefaults.standard.string(forKey: "origin") == origin
    }
    private func verifiedOcr(_ asset: String, asBase64: Bool, isCurrent: () -> Bool) async throws -> NativeOcrExecutor.Output {
        guard asset.hasPrefix(NativeOcrIndex.prefix), isCurrent(),
              let root = Bundle.main.resourceURL?.appendingPathComponent("kot-ocr", isDirectory: true) else { throw NativeOcrIndex.Failure.invalid }
        // Only the small index is verified on the UI actor; model/worker I/O,
        // digest and optional base64 encoding use the bounded executor.
        let index = try shell.readAsset(NativeOcrIndex.index)
        return try await NativeOcrExecutor.read(index, target: asset, root: root, asBase64: asBase64,
                                                isCurrent: isCurrent, digest: { NativeShellRuntime.digest($0) })
    }
    func webView(_ webView: WKWebView, start urlSchemeTask: WKURLSchemeTask) {
        guard allowed, let url = urlSchemeTask.request.url, urlSchemeTask.request.httpMethod == "GET",
              let target = NativeShellPolicy.target(url, host: host), let asset = NativeShellPolicy.asset(target) else {
            NativeShellStartupTrace.record("resource-rejected")
            urlSchemeTask.didFailWithError(NativeShellPolicy.Rejected.request); return
        }
        let id = ObjectIdentifier(urlSchemeTask as AnyObject)
        tasks[id] = urlSchemeTask
        // Keep ownership through the asynchronous OCR read. A stop or
        // detach removes the task; never call a stopped scheme task.
        let epoch = documentState.epoch
        Task { @MainActor in
            guard let task = tasks[id] else { return }
            do {
                guard allowed else { throw NativeShellPolicy.Rejected.request }
                let bytes: Data
                if asset.hasPrefix(NativeOcrIndex.prefix) {
                    let output = try await verifiedOcr(asset, asBase64: false, isCurrent: {
                        self.allowed && self.documentState.epoch == epoch && self.tasks[id] != nil
                    })
                    guard case .bytes(let verified) = output else { throw NativeShellPolicy.Rejected.response }
                    bytes = verified
                } else { bytes = try shell.readAsset(asset) }
                guard allowed else { throw NativeShellPolicy.Rejected.request }
                guard let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: [
                    "Content-Type": NativeShellPolicy.mime(asset), "Cache-Control": "no-store", "Content-Security-Policy": NativeShellPolicy.csp,
                    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"]) else { throw NativeShellPolicy.Rejected.response }
                guard tasks.removeValue(forKey: id) != nil else { return }
                task.didReceive(response); task.didReceive(bytes); task.didFinish()
                if asset == "/" { NativeShellStartupTrace.record("document-served") }
                else if asset == "/static/native-transport.js" { NativeShellStartupTrace.record("transport-script-served") }
                else if asset.hasPrefix("/static/app.js?") { NativeShellStartupTrace.record("app-script-served") }
            } catch {
                if tasks.removeValue(forKey: id) != nil {
                    NativeShellStartupTrace.record("resource-failed")
                    task.didFailWithError(NativeShellPolicy.Rejected.response)
                }
            }
        }
    }
    func webView(_ webView: WKWebView, stop urlSchemeTask: WKURLSchemeTask) { tasks.removeValue(forKey: ObjectIdentifier(urlSchemeTask as AnyObject)) }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard allowed, documentState.committed, message.frameInfo.isMainFrame, let url = message.frameInfo.request.url,
              NativeShellPolicy.document(url, host: host),
              let request = try? NativeShellPolicy.bridgeMessage(message.body) else {
            NativeShellStartupTrace.record("bridge-rejected")
            replyHandler(nil, "Native request rejected"); return
        }
        if request == .storageReady {
            documentState.markStorageReady(); NativeShellStartupTrace.record("storage-ready")
            replyHandler(true, nil); return
        }
        if request == .cancelBackup { backup.cancel(); replyHandler(true, nil); return }
        if case .backupExport(let userID) = request {
            let epoch = documentState.epoch
            guard NativeShellPolicy.target(url, host: host) == "/", !changing,
                  documentState.canDispatch(epoch), let prior = cookie, prior.valid(at: Date()),
                  let presenter = message.webView?.window?.rootViewController else {
                replyHandler("failed", nil); return
            }
            backup.start(origin: origin, token: prior.value, userID: userID, presenter: presenter, current: { [weak self] in
                guard let self else { return false }
                return self.allowed && !self.changing && self.documentState.canDispatch(epoch) &&
                    self.cookie?.value == prior.value && self.cookie?.valid(at: Date()) == true
            }, reply: replyHandler)
            return
        }
        guard case let .fetch(target, method, csrf, payload) = request else { replyHandler(nil, "Native request rejected"); return }
        if !target.hasPrefix("/api/") {
            do {
                guard method == "GET", payload == nil, let asset = NativeShellPolicy.asset(target) else { throw NativeShellPolicy.Rejected.request }
                if asset.hasPrefix(NativeOcrIndex.prefix) {
                    let epoch = documentState.epoch
                    Task { @MainActor in
                        do {
                            let output = try await verifiedOcr(asset, asBase64: true, isCurrent: {
                                self.allowed && self.documentState.committed && self.documentState.epoch == epoch
                            })
                            guard case .base64(let body) = output else { throw NativeShellPolicy.Rejected.response }
                            replyHandler(["status": 200, "type": NativeShellPolicy.mime(asset), "body": body], nil)
                        } catch { replyHandler(nil, "Verified resource unavailable") }
                    }
                } else {
                    replyHandler(result(status: 200, type: NativeShellPolicy.mime(asset), data: try shell.readAsset(asset)), nil)
                }
            } catch { replyHandler(nil, "Verified resource unavailable") }
            return
        }
        let requestedEpoch = documentState.epoch
        let transition = NativeShellPolicy.Authentication.route(method: method, path: String(target.prefix(while: { $0 != "?" })))
        traceAuthentication(transition, "bridge-admitted")
        guard !changing, documentState.canDispatch(requestedEpoch) else {
            traceAuthentication(transition, "storage-rejected")
            replyHandler(nil, "Native storage unavailable"); return
        }
        Task { @MainActor in
            do { replyHandler(try await fetch(target: target, method: method, payload: payload, csrf: csrf, requestedEpoch: requestedEpoch), nil) }
            catch {
                traceAuthentication(transition, "fetch-failed")
                replyHandler(nil, "Native HTTPS request unavailable")
            }
        }
    }
    private func traceAuthentication(_ transition: NativeShellPolicy.Authentication?, _ stage: String) {
        if let transition { NativeShellStartupTrace.record(transition.rawValue + "-" + stage) }
    }
    private func result(status: Int, type: String, data: Data) -> [String: Any] {
        ["status": status, "type": type, "body": data.base64EncodedString()]
    }
    private func fetch(target: String, method: String, payload: Data?, csrf: Bool, requestedEpoch: Int) async throws -> [String: Any] {
        guard allowed, !changing, documentState.canDispatch(requestedEpoch) else { throw NativeShellPolicy.Rejected.request }
        let url = try NativeShellPolicy.apiURL(origin: origin, target: target, method: method, body: payload, csrf: csrf)
        let path = url.path
        let transition = NativeShellPolicy.Authentication.route(method: method, path: path)
        let auth = transition != nil
        let mutating = method != "GET" && method != "HEAD"
        guard auth || inFlight < 8 else { throw NativeShellPolicy.Rejected.request }
        if let transition {
            // Reserve before suspending; no other API or backup may enter.
            // Login/pairing may drain admitted reads, but never earlier writes.
            guard transition.canReserve(active: inFlight, mutations: inFlightMutations) else {
                traceAuthentication(transition, "reservation-rejected")
                throw NativeShellPolicy.Rejected.request
            }
            changing = true; backup.cancel()
        }
        defer { if auth { changing = false } }
        if auth {
            traceAuthentication(transition, "drain-started")
            try await NativeShellPolicy.drainForAuthentication(current: {
                self.allowed && self.changing && self.documentState.canDispatch(requestedEpoch)
            }, active: { self.inFlight })
            traceAuthentication(transition, "drain-finished")
            guard allowed, inFlight == 0, inFlightMutations == 0,
                  documentState.canDispatch(requestedEpoch) else { throw NativeShellPolicy.Rejected.request }
            documentState.invalidateRequests()
        }
        let revision = documentState.epoch, prior = cookie
        inFlight += 1
        if mutating { inFlightMutations += 1 }
        defer {
            inFlight -= 1
            if mutating { inFlightMutations -= 1 }
        }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 8)
        request.httpMethod = method; request.httpBody = payload
        request.setValue("1", forHTTPHeaderField: "X-KidOnTrack")
        request.setValue(origin, forHTTPHeaderField: "Origin")
        if payload != nil { request.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        if let prior, prior.valid(at: Date()) { request.setValue(NativeShellPolicy.cookieName + "=" + prior.value, forHTTPHeaderField: "Cookie") }
        traceAuthentication(transition, "request-started")
        let (bytes, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse, http.url == url, (200...599).contains(http.statusCode),
              !(300...399).contains(http.statusCode) else { throw NativeShellPolicy.Rejected.response }
        var data = Data()
        for try await byte in bytes {
            guard data.count < NativeShellPolicy.maxResponse else { throw NativeShellPolicy.Rejected.response }
            data.append(byte)
        }
        guard allowed, documentState.canDispatch(revision) else { throw NativeShellPolicy.Rejected.session }
        if http.statusCode == 401 && !auth { backup.cancel() }
        let type = try NativeShellPolicy.responseType(method: method, status: http.statusCode, type: http.value(forHTTPHeaderField: "Content-Type"), bytes: data.count)
        let change = try NativeShellPolicy.cookie(http.value(forHTTPHeaderField: "Set-Cookie"), now: Date())
        switch change {
        case .unchanged:
            if auth && (200...299).contains(http.statusCode) { throw NativeShellPolicy.Rejected.session }
        case .clear:
            guard auth, path == "/api/logout", (200...299).contains(http.statusCode) else { throw NativeShellPolicy.Rejected.session }
            do { try NativeShellVault.write(nil, profile: profile, origin: origin); cookie = nil }
            catch { detach(); throw error }
            traceAuthentication(transition, "vault-cleared")
            // The admitted successful deletion cookie is authoritative for
            // logout, including a bodyless 204/205. The shared UI expects JSON.
            return result(status: 200, type: "application/json", data: Data(#"{"ok":true}"#.utf8))
        case .replace(let value):
            guard (200...299).contains(http.statusCode),
                  (auth && path != "/api/logout") || (method == "GET" && path == "/api/me" && value.value == prior?.value) else { throw NativeShellPolicy.Rejected.session }
            if auth {
                data = try NativeAuthResponse.canonical(path: path, status: http.statusCode, type: type, data: data)
            }
            do { try NativeShellVault.write(value, profile: profile, origin: origin); cookie = value }
            catch { detach(); throw error }
            traceAuthentication(transition, "vault-set")
        }
        return result(status: http.statusCode, type: type, data: data)
    }
}
