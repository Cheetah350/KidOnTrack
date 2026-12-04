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
        try NativeProfileJournal.commit(root, profile: id)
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
        print("iOS migration journal: 11 contracts PASS")
    }
}
