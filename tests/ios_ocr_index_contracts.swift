import Foundation

@main enum Contracts {
    static func main() throws {
        let hash = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
        let names = ["tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
            "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
            "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
            "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
            "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt"].sorted()
        let index = "KOT-OCR-INDEX-1\n\(names.count)\n" + names.map { "5 \(hash) \($0)\n" }.joined()
        let target = NativeOcrIndex.prefix + "worker.min.js"
        func read(_ raw: String, _ path: String, _ value: String) throws -> Data {
            // Synthetic digest adapter: CryptoKit call site is tested on Apple SDK.
            try NativeOcrIndex.read(Data(raw.utf8), target: path, source: { _, _ in Data(value.utf8) }, digest: { $0 == Data("hello".utf8) ? hash : "invalid" })
        }
        let valid = try read(index, target, "hello")
        precondition(valid == Data("hello".utf8))
        func reject(_ raw: String, _ path: String = target, _ value: String = "hello") {
            do { _ = try read(raw, path, value); preconditionFailure("accepted invalid OCR resource") } catch { }
        }
        for value in ["jello", "hell", "helloo"] { reject(index, target, value) }
        for path in [target+"?v=1", NativeOcrIndex.prefix+"../worker.min.js", "/static/worker.min.js", NativeOcrIndex.prefix+"unknown.js"] { reject(index, path) }
        for invalid in ["KOT-OCR-INDEX-1\n0\n", index.replacingOccurrences(of: "worker.min.js\n", with: "unknown.js\n"),
            index.replacingOccurrences(of: "5 ", with: "05 "), index.replacingOccurrences(of: "5 ", with: "8388609 "),
            index.replacingOccurrences(of: "5 ", with: "8388608 "), index.replacingOccurrences(of: "\n", with: "\r\n"),
            index+"\n", index.replacingOccurrences(of: "\n18\n", with: "\n17\n"), index.replacingOccurrences(of: "tesseract.min.js\n", with: "worker.min.js\n")] { reject(invalid) }
        print("17 OCR index/byte-contract checks PASS (synthetic digest adapter)")
    }
}
