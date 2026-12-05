import Foundation

/// The caller supplies the index read from the independently pinned core.
enum NativeOcrIndex {
    enum Failure: Error { case invalid }
    static let index = "/static/ocr-index.kot"
    static let prefix = "/static/vendor/tesseract/"
    private static let required: Set<String> = ["tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
        "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
        "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
        "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
        "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt"]
    struct Entry { let size: Int; let digest: String }
    private static func matches(_ text: String, _ pattern: String) -> Bool {
        text.range(of: pattern, options: .regularExpression) != nil
    }
    private static func allowed(_ name: String) -> Bool {
        name.utf8.count <= 256 && (required.contains(name) || matches(name, #"\Acore/tesseract-core(?:-[a-z0-9]+){1,4}\.wasm(?:\.js)?\z"#))
    }
    static func parse(_ raw: Data) throws -> [String: Entry] {
        guard raw.count <= 65536, raw.allSatisfy({ $0 == 10 || (32...126).contains($0) }),
              let text = String(data: raw, encoding: .ascii) else { throw Failure.invalid }
        let lines = text.components(separatedBy: "\n")
        guard lines.count >= 3, lines[0] == "KOT-OCR-INDEX-1", matches(lines[1], #"\A(?:0|[1-9][0-9]?)\z"#),
              let count = Int(lines[1]), count <= 64, lines.count == count + 3, lines.last == "" else { throw Failure.invalid }
        var entries: [String: Entry] = [:], previous = "", total = 0
        for line in lines[2..<(count+2)] {
            let fields = line.components(separatedBy: " ")
            guard fields.count == 3, matches(fields[0], #"\A[1-9][0-9]{0,7}\z"#),
                  let size = Int(fields[0]), size <= 8 * 1024 * 1024, size <= 96 * 1024 * 1024 - total,
                  matches(fields[1], #"\A[a-f0-9]{64}\z"#), allowed(fields[2]), fields[2] > previous else { throw Failure.invalid }
            total += size; previous = fields[2]; entries[previous] = Entry(size: size, digest: fields[1])
        }
        guard count == 0 || required.isSubset(of: Set(entries.keys)) else { throw Failure.invalid }
        return entries
    }
    static func read(_ raw: Data, target: String, source: (String, Int) throws -> Data, digest: (Data) -> String) throws -> Data {
        guard target.hasPrefix(prefix) else { throw Failure.invalid }
        let name = String(target.dropFirst(prefix.count))
        guard let entry = try parse(raw)[name] else { throw Failure.invalid }
        let data = try source(name, entry.size)
        guard data.count == entry.size, digest(data) == entry.digest else { throw Failure.invalid }
        return data
    }
}
