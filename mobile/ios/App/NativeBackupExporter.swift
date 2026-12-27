import Foundation
import UIKit
import UniformTypeIdentifiers

/// The only native network paths are the two fixed authenticated export
/// endpoints. Stream directly into a device-protected temporary file.
private enum NativeBackupTransfer {
    static let route = "/api/backup/export"
    static func request(origin: String, token: String, userID: Int, check: Bool) throws -> URLRequest {
        let data = Data("{\"user_id\":\(userID)}".utf8)
        let url = try NativeShellPolicy.apiURL(origin: origin, target: route + (check ? "/check" : ""), method: "POST", body: data, csrf: true)
        guard NativeShellPolicy.Session.validToken(token), (1...9_007_199_254_740_991).contains(userID) else { throw NativeBackupFile.Failure.invalid }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: check ? 8 : 120)
        request.httpMethod = "POST"; request.httpBody = data
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("identity", forHTTPHeaderField: "Accept-Encoding")
        request.setValue("1", forHTTPHeaderField: "X-KidOnTrack")
        request.setValue(origin, forHTTPHeaderField: "Origin")
        request.setValue(NativeShellPolicy.cookieName + "=" + token, forHTTPHeaderField: "Cookie")
        return request
    }
    static func session(_ transport: FamilyTransport) -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false; config.httpCookieStorage = nil; config.urlCredentialStorage = nil
        config.urlCache = nil; config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.timeoutIntervalForResource = 15 * 60; config.waitsForConnectivity = false
        return URLSession(configuration: config, delegate: transport, delegateQueue: nil)
    }
    static func download(transport: FamilyTransport, origin: String, token: String, userID: Int, root: URL) async throws -> URL {
        let fm = FileManager.default, directory = root.appendingPathComponent(UUID().uuidString.lowercased(), isDirectory: true)
        try fm.createDirectory(at: directory, withIntermediateDirectories: false, attributes: [.protectionKey: FileProtectionType.complete])
        var success = false
        defer { if !success { try? fm.removeItem(at: directory) } }
        try Task.checkCancellation()
        let session = self.session(transport)
        defer { session.invalidateAndCancel() }
        let req = try request(origin: origin, token: token, userID: userID, check: false)
        let (bytes, response) = try await session.bytes(for: req)
        guard let http = response as? HTTPURLResponse, http.url == req.url else { throw NativeBackupFile.Failure.invalid }
        let free = (try fm.attributesOfFileSystem(forPath: root.path)[.systemFreeSize] as? NSNumber)?.int64Value ?? 0
        let size = try NativeBackupFile.length(status: http.statusCode, type: http.value(forHTTPHeaderField: "Content-Type"),
            declared: http.value(forHTTPHeaderField: "Content-Length"), encoding: http.value(forHTTPHeaderField: "Content-Encoding"),
            hasCookie: http.value(forHTTPHeaderField: "Set-Cookie") != nil, available: free)
        let file = directory.appendingPathComponent("KidOnTrack.sqlite3")
        guard fm.createFile(atPath: file.path, contents: nil, attributes: [.protectionKey: FileProtectionType.complete]) else { throw NativeBackupFile.Failure.invalid }
        let out = try FileHandle(forWritingTo: file)
        do {
            var written: Int64 = 0, chunk = Data()
            chunk.reserveCapacity(NativeBackupFile.buffer)
            for try await byte in bytes {
                guard written + Int64(chunk.count) < size else { throw NativeBackupFile.Failure.invalid }
                chunk.append(byte)
                if chunk.count == NativeBackupFile.buffer {
                    try Task.checkCancellation()
                    try out.write(contentsOf: chunk); written += Int64(chunk.count); chunk.removeAll(keepingCapacity: true)
                }
            }
            try Task.checkCancellation()
            try out.write(contentsOf: chunk); written += Int64(chunk.count)
            guard written == size else { throw NativeBackupFile.Failure.invalid }
            try out.synchronize(); try out.close()
        } catch { try? out.close(); throw error }
        try NativeBackupFile.validate(file, size: size)
        try await confirm(origin: origin, token: token, userID: userID, session: session)
        success = true
        return file
    }
    private static func confirm(origin: String, token: String, userID: Int, session: URLSession) async throws {
        let confirmation = try request(origin: origin, token: token, userID: userID, check: true)
        let (empty, checked) = try await session.bytes(for: confirmation)
        guard let result = checked as? HTTPURLResponse, result.url == confirmation.url else { throw NativeBackupFile.Failure.invalid }
        if result.statusCode == 401 { throw NativeBackupFile.Failure.unauthorized }
        guard result.statusCode == 204, result.value(forHTTPHeaderField: "Set-Cookie") == nil else { throw NativeBackupFile.Failure.invalid }
        for try await _ in empty { throw NativeBackupFile.Failure.invalid }
        try Task.checkCancellation()
    }

    /// The folder picker returns access to a directory, not the backup itself.
    /// Reauthorize after the picker closes, then copy under coordinated access.
    static func save(_ source: URL, folder: URL, transport: FamilyTransport, origin: String, token: String, userID: Int) async throws {
        try Task.checkCancellation()
        let session = self.session(transport)
        defer { session.invalidateAndCancel() }
        try await confirm(origin: origin, token: token, userID: userID, session: session)
        guard folder.isFileURL, folder.startAccessingSecurityScopedResource() else { throw NativeBackupFile.Failure.invalid }
        defer { folder.stopAccessingSecurityScopedResource() }
        try Task.checkCancellation()
        var error: NSError?
        var outcome: Result<Void, Error> = .failure(NativeBackupFile.Failure.invalid)
        NSFileCoordinator().coordinate(writingItemAt: folder, options: [], error: &error) { destination in
            outcome = Result {
                let fm = FileManager.default
                guard try fm.attributesOfItem(atPath: destination.path)[.type] as? FileAttributeType == .typeDirectory else { throw NativeBackupFile.Failure.invalid }
                let size = (try fm.attributesOfItem(atPath: source.path)[.size] as? NSNumber)?.int64Value ?? 0
                try NativeBackupFile.validate(source, size: size)
                // Never overwrite an existing backup, even if a provider
                // changes the folder while the picker is open.
                let name = "KidOnTrack-" + UUID().uuidString.lowercased() + ".sqlite3"
                let target = destination.appendingPathComponent(name)
                try Task.checkCancellation()
                try Data().write(to: target, options: .withoutOverwriting)
                var complete = false
                defer { if !complete { try? fm.removeItem(at: target) } }
                let input = try FileHandle(forReadingFrom: source)
                defer { try? input.close() }
                let output = try FileHandle(forWritingTo: target)
                do {
                    var written: Int64 = 0
                    while written < size {
                        try Task.checkCancellation()
                        guard let chunk = try input.read(upToCount: Int(min(Int64(NativeBackupFile.buffer), size-written))),
                              !chunk.isEmpty else { throw NativeBackupFile.Failure.invalid }
                        try output.write(contentsOf: chunk); written += Int64(chunk.count)
                    }
                    guard (try input.read(upToCount: 1) ?? Data()).isEmpty else { throw NativeBackupFile.Failure.invalid }
                    try Task.checkCancellation()
                    try output.synchronize(); try output.close()
                    complete = true
                } catch { try? output.close(); throw error }
            }
        }
        if let error { throw error }
        try outcome.get()
    }
}

/// One export per renderer; no JS blob, no destination supplied by JS.
/// On navigation, session changes or teardown, abort the transfer or picker.
@MainActor final class NativeBackupExporter: NSObject, UIDocumentPickerDelegate, UIAdaptivePresentationControllerDelegate {
    private static let prepared: URL? = {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent("kot-backup-export", isDirectory: true)
        do {
            if !fm.fileExists(atPath: root.path) {
                try fm.createDirectory(at: root, withIntermediateDirectories: false, attributes: [.protectionKey: FileProtectionType.complete])
            }
            guard try fm.attributesOfItem(atPath: root.path)[.type] as? FileAttributeType == .typeDirectory else { return nil }
            for child in try fm.contentsOfDirectory(at: root, includingPropertiesForKeys: []) {
                guard UUID(uuidString: child.lastPathComponent)?.uuidString.lowercased() == child.lastPathComponent,
                      try fm.attributesOfItem(atPath: child.path)[.type] as? FileAttributeType == .typeDirectory else { return nil }
                try fm.removeItem(at: child)
            }
            return root
        } catch { return nil }
    }()
    private final class Job {
        let current: () -> Bool
        let reply: (Any?, String?) -> Void
        let origin: String, token: String, userID: Int
        weak var presenter: UIViewController?
        var work: Task<URL, Error>?
        var saving: Task<Void, Error>?
        var file: URL?
        var picker: UIDocumentPickerViewController?
        var cancelled = false
        init(origin: String, token: String, userID: Int, presenter: UIViewController, current: @escaping () -> Bool, reply: @escaping (Any?, String?) -> Void) {
            self.origin = origin; self.token = token; self.userID = userID
            self.presenter = presenter; self.current = current; self.reply = reply
        }
    }
    private var job: Job?
    // Keep the initiating shell's immutable trust policy even if a pending
    // export races with Forget server while the document picker is open.
    private let transport: FamilyTransport
    init(transport: FamilyTransport) {
        self.transport = transport
        super.init()
        _ = Self.prepared
    }
    func start(origin: String, token: String, userID: Int, presenter: UIViewController,
               current: @escaping () -> Bool, reply: @escaping (Any?, String?) -> Void) {
        guard job == nil, let root = Self.prepared, current() else { reply("failed", nil); return }
        let next = Job(origin: origin, token: token, userID: userID, presenter: presenter, current: current, reply: reply)
        job = next
        let work = Task.detached(priority: .userInitiated) { [transport] in
            try await NativeBackupTransfer.download(transport: transport, origin: origin, token: token, userID: userID, root: root)
        }
        next.work = work
        Task { @MainActor in
            do {
                next.file = try await work.value
                next.work = nil
                guard job === next, !next.cancelled, next.current(),
                      let presenter = next.presenter, presenter.viewIfLoaded?.window != nil,
                      presenter.presentedViewController == nil, next.file != nil else {
                    finish(next, "cancelled"); return
                }
                let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.folder], asCopy: false)
                picker.allowsMultipleSelection = false
                picker.delegate = self
                next.picker = picker
                presenter.present(picker, animated: true)
                picker.presentationController?.delegate = self
            } catch NativeBackupFile.Failure.unauthorized { finish(next, "unauthorized") }
            catch { finish(next, next.cancelled ? "cancelled" : "failed") }
        }
    }
    func cancel() {
        guard let job else { return }
        job.cancelled = true; job.work?.cancel(); job.saving?.cancel()
        if let picker = job.picker {
            picker.dismiss(animated: true) { [weak self] in self?.finish(job, "cancelled") }
        }
    }
    private func finish(_ next: Job, _ status: String) {
        guard job === next else { return }
        job = nil
        var result = !next.cancelled && next.current() ? status : "cancelled"
        if let file = next.file {
            do { try FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
            catch { result = "failed" }
        }
        next.picker = nil
        next.reply(result, nil)
    }
    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        guard let job, job.picker === controller else { return }
        guard urls.count == 1, let folder = urls.first, let file = job.file, !job.cancelled, job.current() else {
            finish(job, "cancelled"); return
        }
        job.picker = nil
        let origin = job.origin, token = job.token, userID = job.userID
        let work = Task.detached(priority: .userInitiated) { [transport] in
            try await NativeBackupTransfer.save(file, folder: folder, transport: transport, origin: origin, token: token, userID: userID)
        }
        job.saving = work
        Task { @MainActor in
            do { try await work.value; finish(job, "saved") }
            catch NativeBackupFile.Failure.unauthorized { finish(job, "unauthorized") }
            catch { finish(job, job.cancelled ? "cancelled" : "failed") }
        }
    }
    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        guard let job, job.picker === controller else { return }
        finish(job, "cancelled")
    }
    func presentationControllerDidDismiss(_ presentationController: UIPresentationController) {
        guard let job, job.picker === presentationController.presentedViewController else { return }
        finish(job, "cancelled")
    }
}
