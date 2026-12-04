import Foundation

/// Strict shared KOT-SHELL-PACKAGE-1 grammar. Parsing does not establish trust.
struct ShellPackageMetadata {
    enum Invalid: Error { case package }
    struct Asset {
        let url: String
        let bytes: Int
        let sha256: String
    }
    static let maxBytes = 8 * 1024 * 1024
    static let maxMetadata = 512 * 1024
    let bundle: String
    let key: String
    let signature: String
    let worker: String
    let assets: [Asset]

    static func hex64(_ s: String) -> Bool {
        s.utf8.count == 64 && s.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }
    static func safeURL(_ s: String) -> Bool {
        guard s.utf8.count <= 1024, s.hasPrefix("/"), !s.hasPrefix("//"),
              s.utf8.allSatisfy({ (65...90).contains($0) || (97...122).contains($0) ||
                  (48...57).contains($0) || [95,46,47,63,61,38,45].contains(Int($0)) }) else { return false }
        let parts = s.split(separator: "?", omittingEmptySubsequences: false)
        guard parts.count <= 2, parts.count == 1 || !parts[1].isEmpty else { return false }
        let path = parts[0]
        if path == "/" || path == "/manifest.webmanifest" { return parts.count == 1 }
        return path.hasPrefix("/static/") && path.dropFirst(8).split(separator: "/", omittingEmptySubsequences: false)
            .allSatisfy { !$0.isEmpty && $0 != "." && $0 != ".." }
    }
    // Shared by package parsing and cryptographic verification. This is the
    // signer's static-tree mapping, not a local package filename.
    static func physicalPath(_ url: String) -> String? {
        guard safeURL(url) else { return nil }
        let path = url.split(separator: "?", omittingEmptySubsequences: false)[0]
        if path == "/" { return "index.html" }
        if path == "/manifest.webmanifest" { return "manifest.webmanifest" }
        return String(path.dropFirst(8))
    }
    private static func decimal(_ s: String, digits: Int) -> Int? {
        guard !s.isEmpty, s.utf8.count <= digits, s == "0" || !s.hasPrefix("0"),
              s.utf8.allSatisfy({ (48...57).contains($0) }) else { return nil }
        return Int(s)
    }
    static func parse(_ raw: Data) throws -> ShellPackageMetadata {
        guard raw.count <= maxMetadata, raw.allSatisfy({ $0 == 10 || (32...126).contains($0) }),
              let text = String(data: raw, encoding: .ascii) else { throw Invalid.package }
        let lines = text.components(separatedBy: "\n")
        guard lines.count >= 8, lines[0] == "KOT-SHELL-PACKAGE-1", lines.last == "",
              hex64(lines[1]), hex64(lines[2]), hex64(lines[4]), lines[3].utf8.count == 88,
              let signature = Data(base64Encoded: lines[3]), signature.count == 64,
              signature.base64EncodedString() == lines[3], let count = decimal(lines[5], digits: 3),
              (1...256).contains(count), lines.count == count + 7 else { throw Invalid.package }
        var assets: [Asset] = [], seen = Set<String>(), files = Set<String>(), total = 0
        for line in lines[6..<(6+count)] {
            let fields = line.components(separatedBy: " ")
            guard fields.count == 3, let size = decimal(fields[0], digits: 8), size <= maxBytes-total,
                  hex64(fields[1]), let file = physicalPath(fields[2]),
                  seen.insert(fields[2]).inserted, files.insert(file).inserted else { throw Invalid.package }
            total += size
            assets.append(Asset(url: fields[2], bytes: size, sha256: fields[1]))
        }
        guard seen.contains("/") else { throw Invalid.package }
        return ShellPackageMetadata(bundle: lines[1], key: lines[2], signature: lines[3], worker: lines[4], assets: assets)
    }
    static func generation(_ name: String, bundle: String) -> Bool {
        guard hex64(bundle), name.utf8.count == 101, name.hasPrefix(bundle+"-") else { return false }
        let suffix = String(name.dropFirst(65))
        return UUID(uuidString: suffix)?.uuidString.lowercased() == suffix
    }
}
