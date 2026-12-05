import Foundation

/// One heavy OCR read at a time, shared by every renderer. Only the small
/// authenticated index and request metadata are retained by queued requests.
@MainActor enum NativeOcrExecutor {
    enum Output: Sendable { case bytes(Data), base64(String) }
    private static var busy = false
    private static var waiters: [CheckedContinuation<Void, Never>] = []
    private static let maxWaiting = 15

    static func read(_ index: Data, target: String, root: URL, asBase64: Bool,
                     isCurrent: () -> Bool, digest: @escaping @Sendable (Data) -> String) async throws -> Output {
        guard isCurrent(), index.count <= 65536 else { throw NativeOcrIndex.Failure.invalid }
        if busy {
            guard waiters.count < maxWaiting else { throw NativeOcrIndex.Failure.invalid }
            await withCheckedContinuation { waiters.append($0) }
        } else { busy = true }
        defer {
            if waiters.isEmpty { busy = false }
            else { waiters.removeFirst().resume() }
        }
        try Task.checkCancellation()
        guard isCurrent() else { throw NativeOcrIndex.Failure.invalid }
        let output = try await Task.detached(priority: .userInitiated) {
            let bytes = try NativeOcrIndex.read(index, target: target, source: { name, size in
                try readFile(root: root, name: name, size: size)
            }, digest: digest)
            return asBase64 ? Output.base64(bytes.base64EncodedString()) : Output.bytes(bytes)
        }.value
        try Task.checkCancellation()
        guard isCurrent() else { throw NativeOcrIndex.Failure.invalid }
        return output
    }

    nonisolated private static func readFile(root: URL, name: String, size: Int) throws -> Data {
        var path = root
        let fm = FileManager.default
        guard try fm.attributesOfItem(atPath: path.path)[.type] as? FileAttributeType == .typeDirectory else { throw NativeOcrIndex.Failure.invalid }
        let parts = name.split(separator: "/")
        for (offset, part) in parts.enumerated() {
            path = path.appendingPathComponent(String(part))
            let attrs = try fm.attributesOfItem(atPath: path.path)
            let expected: FileAttributeType = offset == parts.count - 1 ? .typeRegular : .typeDirectory
            guard attrs[.type] as? FileAttributeType == expected else { throw NativeOcrIndex.Failure.invalid }
        }
        let file = try FileHandle(forReadingFrom: path)
        defer { try? file.close() }
        var data = Data()
        while data.count <= size {
            guard let next = try file.read(upToCount: min(65536, size + 1 - data.count)), !next.isEmpty else { break }
            data.append(next)
            if data.count > size { throw NativeOcrIndex.Failure.invalid }
        }
        return data
    }
}
