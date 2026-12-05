import Foundation

/// App-private migration journal. Never stores a session or family data.
/// The final marker is written only after verified copy and vault commit.
enum NativeProfileJournal {
    enum Failure: Error { case invalid }
    private static let markerName = "profile-v1", pendingName = "profile-migration-v1"
    private static func validID(_ value: String) -> Bool { UUID(uuidString: value)?.uuidString.lowercased() == value }
    private static func read(_ url: URL, size: Int) throws -> String? {
        let attrs: [FileAttributeKey: Any]
        do { attrs = try FileManager.default.attributesOfItem(atPath: url.path) }
        catch let error as NSError where error.domain == NSCocoaErrorDomain && (error.code == NSFileNoSuchFileError || error.code == NSFileReadNoSuchFileError) { return nil }
        guard attrs[.type] as? FileAttributeType == .typeRegular, (attrs[.size] as? NSNumber)?.intValue == size,
              let value = String(data: try Data(contentsOf: url), encoding: .ascii), value.utf8.count == size else { throw Failure.invalid }
        return value
    }
    private static func publish(_ value: String, to destination: URL) throws {
        let tmp = destination.deletingLastPathComponent().appendingPathComponent(".profile-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: tmp) }
        try Data(value.utf8).write(to: tmp, options: .withoutOverwriting)
        try FileManager.default.moveItem(at: tmp, to: destination)
    }
    static func marker(_ root: URL) throws -> String? {
        guard let value = try read(root.appendingPathComponent(markerName), size: 36) else { return nil }
        guard validID(value) else { throw Failure.invalid }
        return value
    }
    private static func validOriginHash(_ value: String) -> Bool {
        value.range(of: #"\A[a-f0-9]{64}\z"#, options: .regularExpression) != nil
    }
    private static func pendingRecord(_ root: URL) throws -> (origin: String, profile: String)? {
        guard let value = try read(root.appendingPathComponent(pendingName), size: 101) else { return nil }
        let fields = value.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        guard fields.count == 2, validOriginHash(fields[0]), validID(fields[1]) else { throw Failure.invalid }
        return (fields[0], fields[1])
    }
    static func pending(_ root: URL, originHash: String) throws -> String {
        guard validOriginHash(originHash), try marker(root) == nil else { throw Failure.invalid }
        if let record = try pendingRecord(root) {
            guard record.origin == originHash else { throw Failure.invalid }
            return record.profile
        }
        let id = UUID().uuidString.lowercased()
        try publish(originHash + "\n" + id, to: root.appendingPathComponent(pendingName))
        return id
    }
    static func commit(_ root: URL, profile: String, originHash: String? = nil) throws {
        guard validID(profile), try marker(root) == nil else { throw Failure.invalid }
        let record = try pendingRecord(root)
        if let originHash {
            guard let record, record.origin == originHash, record.profile == profile else { throw Failure.invalid }
        } else {
            // Fresh setup must not publish over an interrupted legacy migration.
            guard record == nil else { throw Failure.invalid }
        }
        try publish(profile, to: root.appendingPathComponent(markerName))
    }
    /// Only known non-family preferences may cross origins without a live
    /// session. A missing/opaque partition or any stored snapshot is not empty.
    static func allowsSessionlessMigration(_ payload: [String: Any]) -> Bool {
        guard Set(payload.keys) == ["local", "state"], payload["state"] is NSNull,
              let local = payload["local"] as? [String: String],
              Set(local.keys).isSubset(of: ["kot-offline-generation", "kot-offline-change", "kidontrack-language", "myroutine-theme"]),
              let generation = local["kot-offline-generation"],
              validLocalMarker(generation) || generation.range(of: #"\Arevoked:[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}:[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil else { return false }
        if let change = local["kot-offline-change"], !validLocalMarker(change) { return false }
        if let language = local["kidontrack-language"], language.range(of: #"\A[a-z]{2}\z"#, options: .regularExpression) == nil { return false }
        if let theme = local["myroutine-theme"], !["light", "dark"].contains(theme) { return false }
        return true
    }
    private static func validLocalMarker(_ value: String) -> Bool {
        value.range(of: #"\A[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil
    }
    static func hasPending(_ root: URL) throws -> Bool {
        try read(root.appendingPathComponent(pendingName), size: 101) != nil
    }
}
