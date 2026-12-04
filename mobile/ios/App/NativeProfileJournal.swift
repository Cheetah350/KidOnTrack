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
    static func pending(_ root: URL, originHash: String) throws -> String {
        guard originHash.range(of: #"\A[a-f0-9]{64}\z"#, options: .regularExpression) != nil,
              try marker(root) == nil else { throw Failure.invalid }
        let url = root.appendingPathComponent(pendingName)
        if let value = try read(url, size: 101) {
            let fields = value.split(separator: "\n", omittingEmptySubsequences: false)
            guard fields.count == 2, fields[0] == originHash, validID(String(fields[1])) else { throw Failure.invalid }
            return String(fields[1])
        }
        let id = UUID().uuidString.lowercased()
        try publish(originHash + "\n" + id, to: url)
        return id
    }
    static func commit(_ root: URL, profile: String) throws {
        guard validID(profile), try marker(root) == nil else { throw Failure.invalid }
        try publish(profile, to: root.appendingPathComponent(markerName))
    }
    static func hasPending(_ root: URL) throws -> Bool {
        try read(root.appendingPathComponent(pendingName), size: 101) != nil
    }
}
