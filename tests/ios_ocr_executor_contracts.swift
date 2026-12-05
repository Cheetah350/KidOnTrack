import Foundation

@main enum Contracts {
    @MainActor static func main() async throws {
        let hash = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
        let names = ["tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
            "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
            "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
            "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
            "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt"].sorted()
        let index = Data(("KOT-OCR-INDEX-1\n\(names.count)\n" + names.map { "5 \(hash) \($0)\n" }.joined()).utf8)
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: root) }
        let file = root.appendingPathComponent("worker.min.js")
        let bytes = Data("hello".utf8), target = NativeOcrIndex.prefix + "worker.min.js"
        try bytes.write(to: file)
        let digest: @Sendable (Data) -> String = { $0 == bytes ? hash : "invalid" }
        func read(_ encoded: Bool = false, current: () -> Bool = { true }) async throws -> NativeOcrExecutor.Output {
            try await NativeOcrExecutor.read(index, target: target, root: root, asBase64: encoded, isCurrent: current, digest: digest)
        }
        func reject(_ action: () async throws -> NativeOcrExecutor.Output) async {
            do { _ = try await action(); preconditionFailure("accepted invalid OCR read") } catch { }
        }
        guard case .bytes(let actual) = try await read(), actual == bytes else { preconditionFailure() }
        guard case .base64(let encoded) = try await read(true), encoded == bytes.base64EncodedString() else { preconditionFailure() }
        await reject { try await read(current: { false }) }
        var checks = 0
        await reject { try await read(current: { checks += 1; return checks < 3 }) }
        precondition(checks == 3)
        for value in ["jello", "hell", "helloo"] {
            try Data(value.utf8).write(to: file)
            await reject { try await read() }
        }
        try FileManager.default.removeItem(at: file)
        await reject { try await read() }
        let other = root.appendingPathComponent("other")
        try bytes.write(to: other)
        try FileManager.default.createSymbolicLink(at: file, withDestinationURL: other)
        await reject { try await read() }
        try FileManager.default.removeItem(at: file)
        try bytes.write(to: file)
        guard case .bytes(let restored) = try await read(), restored == bytes else { preconditionFailure() }
        print("10 OCR executor/file contracts PASS (synthetic digest adapter)")
    }
}
