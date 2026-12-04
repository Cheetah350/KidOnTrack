import Foundation
import CryptoKit

/// Candidate native store for an app-private root; not connected to WKWebView.
/// Caller supplies pins authenticated independently of the family server.
final class VerifiedShellStore {
    private let root: URL
    private let lock = NSLock()
    private static let fm = FileManager.default
    private static let invalid = ShellPackageMetadata.Invalid.package

    init(privateDirectory: URL) throws {
        guard privateDirectory.isFileURL else { throw Self.invalid }
        try Self.directory(privateDirectory)
        root = privateDirectory.standardizedFileURL.resolvingSymlinksInPath()
    }
    private static func directory(_ url: URL) throws {
        let attributes = try fm.attributesOfItem(atPath:url.path)
        guard attributes[.type] as? FileAttributeType == .typeDirectory else { throw invalid }
    }
    // The canonical root may not be redirected after construction.
    private static func requireRoot(_ url: URL) throws {
        try directory(url)
        guard url.resolvingSymlinksInPath().path == url.path else { throw invalid }
    }
    private static func regular(_ url: URL) throws {
        let attributes = try fm.attributesOfItem(atPath:url.path)
        guard attributes[.type] as? FileAttributeType == .typeRegular else { throw invalid }
    }
    private static func requireMarkerDestination(_ marker: URL) throws {
        // fileExists follows a symlink and treats a dangling link as absent.
        // Inspect the directory entry itself and reject anything non-regular.
        do {
            let attributes = try fm.attributesOfItem(atPath:marker.path)
            guard attributes[.type] as? FileAttributeType == .typeRegular else {
                throw CocoaError(.fileWriteInvalidFileName)
            }
        } catch let error as NSError where error.domain == NSCocoaErrorDomain &&
            (error.code == NSFileNoSuchFileError || error.code == NSFileReadNoSuchFileError) {
            return
        }
    }
    private static func read(_ url: URL, max: Int) throws -> Data {
        guard max >= 0, max <= ShellPackageMetadata.maxBytes else { throw invalid }
        try regular(url)
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        var data = Data()
        while let part = try handle.read(upToCount: min(8192,max-data.count+1)), !part.isEmpty {
            guard part.count <= max-data.count else { throw invalid }
            data.append(part)
        }
        return data
    }
    private static func hash(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format:"%02x",$0) }.joined()
    }
    private static func assetName(_ url: String) -> String { hash(Data(url.utf8)) }
    private static func entries(_ url: URL, expected: Set<String>) throws {
        try directory(url)
        var failed = false
        guard let iter = fm.enumerator(at: url, includingPropertiesForKeys: [.isSymbolicLinkKey],
            options: [.skipsSubdirectoryDescendants], errorHandler: { _,_ in failed = true; return false })
        else { throw invalid }
        var remaining = expected
        for case let child as URL in iter {
            guard remaining.remove(child.lastPathComponent) != nil else { throw invalid }
        }
        guard !failed, remaining.isEmpty else { throw invalid }
    }
    private struct Package {
        let directory: URL
        let raw: Data
        let metadata: ShellPackageMetadata
        init(_ url: URL) throws {
            directory = url
            try VerifiedShellStore.entries(url,expected:["manifest.kot","worker.js","assets"])
            raw = try VerifiedShellStore.read(url.appendingPathComponent("manifest.kot"),max:ShellPackageMetadata.maxMetadata)
            metadata = try ShellPackageMetadata.parse(raw)
            try VerifiedShellStore.entries(url.appendingPathComponent("assets"),
                expected:Set(metadata.assets.map { VerifiedShellStore.assetName($0.url) }))
        }
        func asset(_ url: String) -> URL {
            directory.appendingPathComponent("assets").appendingPathComponent(VerifiedShellStore.assetName(url))
        }
        func readAsset(_ url: String) throws -> Data {
            guard let entry = metadata.assets.first(where: { $0.url == url }) else { throw VerifiedShellStore.invalid }
            try VerifiedShellStore.directory(directory)
            try VerifiedShellStore.directory(directory.appendingPathComponent("assets"))
            let bytes = try VerifiedShellStore.read(asset(url),max:entry.bytes)
            guard bytes.count == entry.bytes, VerifiedShellStore.hash(bytes) == entry.sha256 else { throw VerifiedShellStore.invalid }
            return bytes
        }
        func readWorker() throws -> Data {
            try VerifiedShellStore.directory(directory)
            let bytes = try VerifiedShellStore.read(directory.appendingPathComponent("worker.js"),max:ShellPackageMetadata.maxBytes)
            guard VerifiedShellStore.hash(bytes) == metadata.worker else { throw VerifiedShellStore.invalid }
            return bytes
        }
        func verify(rawKey: Data, expectedKey: String, expectedBundle: String) throws {
            let inventory = metadata.assets.map { ShellVerifier.Asset(url:$0.url,bytes:$0.bytes,sha256:$0.sha256) }
            guard ShellVerifier.verify(assets:inventory,workerHash:metadata.worker,
                signatureFormat:"kidontrack-web-shell-ed25519-v1",declaredBundle:metadata.bundle,
                declaredKey:metadata.key,signature:metadata.signature,rawKey:rawKey,
                expectedKey:expectedKey,expectedBundle:expectedBundle,source:{ url in
                    InputStream(data:try url == "/sw.js" ? readWorker() : readAsset(url))
                }) else { throw VerifiedShellStore.invalid }
        }
    }
    struct LoadedShell {
        fileprivate let readVerifiedAsset: (String) throws -> Data
        fileprivate let readVerifiedWorker: () throws -> Data
        let bundleID: String
        func readAsset(_ url: String) throws -> Data { try readVerifiedAsset(url) }
        func readWorker() throws -> Data { try readVerifiedWorker() }
    }
    private func generation(_ name: String, bundle: String) throws -> URL {
        guard ShellPackageMetadata.generation(name,bundle:bundle) else { throw Self.invalid }
        return root.appendingPathComponent(name,isDirectory:true)
    }
    /// Install into a unique generation, without selecting or executing it.
    func install(_ candidate: URL, rawKey: Data, expectedKey: String, expectedBundle: String) throws -> String {
        lock.lock(); defer { lock.unlock() }
        try Self.requireRoot(root)
        let source = try Package(candidate)
        try source.verify(rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)
        let stage = root.appendingPathComponent(".stage-"+UUID().uuidString,isDirectory:true)
        try Self.fm.createDirectory(at:stage,withIntermediateDirectories:false)
        defer { try? Self.fm.removeItem(at:stage) }
        try Self.fm.createDirectory(at:stage.appendingPathComponent("assets"),withIntermediateDirectories:false)
        try source.raw.write(to:stage.appendingPathComponent("manifest.kot"),options:.withoutOverwriting)
        for entry in source.metadata.assets {
            try source.readAsset(entry.url).write(to:stage.appendingPathComponent("assets").appendingPathComponent(Self.assetName(entry.url)),options:.withoutOverwriting)
        }
        try source.readWorker().write(to:stage.appendingPathComponent("worker.js"),options:.withoutOverwriting)
        try Package(stage).verify(rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)
        let name = expectedBundle+"-"+UUID().uuidString.lowercased()
        try Self.fm.moveItem(at:stage,to:generation(name,bundle:expectedBundle))
        return name
    }
    /// Explicitly authorized selection, including rollback. Foundation atomic
    /// replacement in the same private directory; power-loss acceptance pending.
    func select(_ name: String, rawKey: Data, expectedKey: String, expectedBundle: String) throws {
        lock.lock(); defer { lock.unlock() }
        try Self.requireRoot(root)
        try Package(generation(name,bundle:expectedBundle)).verify(rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)
        let marker = root.appendingPathComponent("active")
        try Self.requireMarkerDestination(marker)
        try Data((name+"\n").utf8).write(to:marker,options:.atomic)
    }
    func load(rawKey: Data, expectedKey: String, expectedBundle: String) throws -> LoadedShell {
        lock.lock(); defer { lock.unlock() }
        try Self.requireRoot(root)
        let raw = try Self.read(root.appendingPathComponent("active"),max:128)
        guard let marker = String(data:raw,encoding:.ascii), marker.hasSuffix("\n") else { throw Self.invalid }
        guard raw.count == 102 else { throw Self.invalid }
        return try verifiedGeneration(String(marker.dropLast()),rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)
    }
    /// Inspect a bounded directory for the exact independently authorized
    /// identity. No marker write, automatic execution or implicit rollback.
    func findVerifiedGeneration(rawKey: Data, expectedKey: String, expectedBundle: String) throws -> String {
        lock.lock(); defer { lock.unlock() }
        guard ShellPackageMetadata.hex64(expectedBundle) else { throw Self.invalid }
        try Self.requireRoot(root)
        var failed = false
        guard let entries = Self.fm.enumerator(at:root,includingPropertiesForKeys:[],
            options:[.skipsSubdirectoryDescendants],errorHandler:{ _,_ in failed = true; return false }) else { throw Self.invalid }
        var names: [String] = []; var seen = 0
        for case let entry as URL in entries {
            seen += 1
            guard seen <= 64 else { throw Self.invalid }
            let name = entry.lastPathComponent
            if ShellPackageMetadata.generation(name,bundle:expectedBundle) {
                names.append(name)
                guard names.count <= 4 else { throw Self.invalid }
            }
        }
        guard !failed else { throw Self.invalid }
        for name in names.sorted() {
            if (try? verifiedGeneration(name,rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)) != nil { return name }
        }
        throw Self.invalid
    }
    /// Read an explicitly authorized generation without modifying the marker.
    func loadGeneration(_ name: String, rawKey: Data, expectedKey: String, expectedBundle: String) throws -> LoadedShell {
        lock.lock(); defer { lock.unlock() }
        return try verifiedGeneration(name,rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)
    }
    private func verifiedGeneration(_ name: String, rawKey: Data, expectedKey: String, expectedBundle: String) throws -> LoadedShell {
        try Self.requireRoot(root)
        let package = try Package(generation(name,bundle:expectedBundle))
        try package.verify(rawKey:rawKey,expectedKey:expectedKey,expectedBundle:expectedBundle)
        return LoadedShell(readVerifiedAsset:{ [root] url in
            try Self.requireRoot(root)
            return try package.readAsset(url)
        },readVerifiedWorker:{ [root] in
            try Self.requireRoot(root)
            return try package.readWorker()
        },bundleID:package.metadata.bundle)
    }
}
