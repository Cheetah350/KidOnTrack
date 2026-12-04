import Foundation

@main struct Contracts {
    static func main() throws {
        let fm = FileManager.default, root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at: root, withIntermediateDirectories: false)
        defer { try? fm.removeItem(at: root) }
        let hash = String(repeating: "a", count: 64), other = String(repeating: "b", count: 64)
        func reject(_ action: () throws -> Void) { do { try action(); fatalError("accepted invalid fixture") } catch {} }
        func check(_ condition: Bool) { precondition(condition) }
        check(try NativeProfileJournal.marker(root) == nil)
        check(try !NativeProfileJournal.hasPending(root))
        let id = try NativeProfileJournal.pending(root, originHash: hash)
        check(try NativeProfileJournal.hasPending(root))
        check(try NativeProfileJournal.marker(root) == nil)
        check(try NativeProfileJournal.pending(root, originHash: hash) == id)
        reject { _ = try NativeProfileJournal.pending(root, originHash: other) }
        reject { try NativeProfileJournal.commit(root, profile: UUID().uuidString.lowercased()) }
        reject { try NativeProfileJournal.commit(root, profile: id) }
        reject { try NativeProfileJournal.commit(root, profile: id, originHash: other) }
        reject { try NativeProfileJournal.commit(root, profile: UUID().uuidString.lowercased(), originHash: hash) }
        try NativeProfileJournal.commit(root, profile: id, originHash: hash)
        check(try NativeProfileJournal.marker(root) == id)
        reject { _ = try NativeProfileJournal.pending(root, originHash: hash) }
        reject { try NativeProfileJournal.commit(root, profile: UUID().uuidString.lowercased()) }
        let marker = root.appendingPathComponent("profile-v1")
        try fm.removeItem(at: marker)
        try fm.createSymbolicLink(at: marker, withDestinationURL: root.appendingPathComponent("missing"))
        reject { _ = try NativeProfileJournal.marker(root) }
        try fm.removeItem(at: marker)
        try Data("bad".utf8).write(to: marker)
        reject { _ = try NativeProfileJournal.marker(root) }
        // Fresh setup, missing/corrupt journal, and a migration journal whose
        // profile or origin changed cannot publish the final marker.
        let fresh = root.appendingPathComponent("fresh")
        try fm.createDirectory(at: fresh, withIntermediateDirectories: false)
        let freshID = UUID().uuidString.lowercased()
        reject { try NativeProfileJournal.commit(fresh, profile: freshID, originHash: hash) }
        let journal = fresh.appendingPathComponent("profile-migration-v1")
        try Data((String(repeating: "z", count: 64) + "\n" + freshID).utf8).write(to: journal)
        reject { try NativeProfileJournal.commit(fresh, profile: freshID) }
        reject { try NativeProfileJournal.commit(fresh, profile: freshID, originHash: hash) }
        try fm.removeItem(at: journal)
        try NativeProfileJournal.commit(fresh, profile: freshID)
        check(try NativeProfileJournal.marker(fresh) == freshID)
        // A logged-out/expired profile with only nonprivate preferences can
        // reopen login. All private or unrecognized state requires authentication.
        let local = ["kot-offline-generation": "generation-1", "kot-offline-change": "change-2",
                     "kidontrack-language": "fr", "myroutine-theme": "dark"]
        let blank: [String: Any] = ["local": local, "state": NSNull()]
        check(NativeProfileJournal.allowsSessionlessMigration(blank))
        check(NativeProfileJournal.allowsSessionlessMigration(["local": ["kot-offline-generation": "generation-1"], "state": NSNull()]))
        for invalid: [String: Any] in [
            ["local": [:], "state": NSNull()], ["local": local],
            ["local": local, "state": [:]], ["local": local, "state": ["queue": []]],
            ["local": local, "state": false], ["local": local, "state": NSNull(), "other": true]
        ] { check(!NativeProfileJournal.allowsSessionlessMigration(invalid)) }
        for (key, value) in [("kot-offline-v2", "{}"), ("kot-offline-generation", ""),
                             ("kot-offline-change", String(repeating: "a", count: 129)),
                             ("myroutine-theme", "unknown"), ("kidontrack-language", "fr-BE"),
                             ("unknown", "fixture")] {
            var changed = local; changed[key] = value
            check(!NativeProfileJournal.allowsSessionlessMigration(["local": changed, "state": NSNull()]))
        }
        print("iOS migration journal: 19 contracts; sessionless migration: 14 contracts PASS")
    }
}
