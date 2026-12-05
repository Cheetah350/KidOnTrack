import Foundation

/// Bounded file admission shared by the exporter and Foundation-only tests.
/// The format check is not a substitute for SQLite integrity_check on restore.
enum NativeBackupFile {
    enum Failure: Error { case invalid, unauthorized }
    static let buffer = 64 * 1024
    static let reserve: Int64 = 16 * 1024 * 1024

    static func length(status: Int, type: String?, declared: String?, encoding: String?,
                       hasCookie: Bool, available: Int64) throws -> Int64 {
        if status == 401 { throw Failure.unauthorized }
        guard status == 200, type?.trimmingCharacters(in: .whitespaces).lowercased() == "application/octet-stream",
              let declared, declared.range(of: #"\A[1-9][0-9]{0,18}\z"#, options: .regularExpression) != nil,
              let size = Int64(declared), size >= 512, size % 512 == 0,
              encoding == nil || encoding?.trimmingCharacters(in: .whitespaces).lowercased() == "identity",
              !hasCookie, available >= reserve, size <= available - reserve else { throw Failure.invalid }
        return size
    }
    static func validateHeader(_ bytes: Data, size: Int64) throws {
        let h = Array(bytes)
        guard h.count == 100, h.prefix(16).elementsEqual("SQLite format 3\0".utf8) else { throw Failure.invalid }
        let encodedPage = Int(h[16]) * 256 + Int(h[17]), page = Int64(encodedPage == 1 ? 65536 : encodedPage)
        guard page >= 512, page <= 65536, page & (page - 1) == 0,
              size >= page, size % page == 0 else { throw Failure.invalid }
        func unsigned32(_ i: Int) -> Int64 { h[i..<i+4].reduce(Int64(0)) { $0 * 256 + Int64($1) } }
        let pages = unsigned32(28)
        if pages != 0 && unsigned32(24) == unsigned32(92) && pages != size / page { throw Failure.invalid }
    }
    static func validate(_ url: URL, size: Int64) throws {
        let attrs = try FileManager.default.attributesOfItem(atPath: url.path)
        guard attrs[.type] as? FileAttributeType == .typeRegular,
              (attrs[.size] as? NSNumber)?.int64Value == size else { throw Failure.invalid }
        let file = try FileHandle(forReadingFrom: url)
        defer { try? file.close() }
        guard let header = try file.read(upToCount: 100) else { throw Failure.invalid }
        try validateHeader(header, size: size)
    }
}
