import Foundation

@main struct BackupFileContracts {
    static func main() throws {
        let url = URL(fileURLWithPath: CommandLine.arguments[1])
        let size = (try FileManager.default.attributesOfItem(atPath: url.path)[.size] as! NSNumber).int64Value
        let length = String(size), space = size + NativeBackupFile.reserve, mime = "application/octet-stream"
        var checks = 0
        func check(_ ok: Bool) { precondition(ok); checks += 1 }
        func reject(_ action: () throws -> Void) {
            do { try action(); fatalError("accepted invalid backup") } catch { checks += 1 }
        }
        func admit(_ status: Int = 200, _ type: String? = "application/octet-stream", _ declared: String? = nil,
                   _ encoding: String? = nil, _ cookie: Bool = false, _ free: Int64? = nil) throws -> Int64 {
            try NativeBackupFile.length(status: status, type: type, declared: declared ?? length,
                                       encoding: encoding, hasCookie: cookie, available: free ?? space)
        }
        check(size > 64 * 1024 * 1024)
        check(try admit() == size)
        check(try admit(200, mime, length, "identity") == size)
        reject { _ = try admit(206) }
        reject { _ = try admit(401) }
        reject { _ = try admit(200, "text/html") }
        reject { _ = try admit(200, mime, length, "gzip") }
        reject { _ = try admit(200, mime, length, nil, true) }
        reject { _ = try admit(200, mime, length, nil, false, space-1) }
        for bad in ["0", "511", "513", "+512", " 512", "0512", "9999999999999999999"] {
            reject { _ = try admit(200, mime, bad, nil, false, Int64.max) }
        }
        reject { _ = try NativeBackupFile.length(status: 200, type: mime, declared: nil, encoding: nil, hasCookie: false, available: space) }
        try NativeBackupFile.validate(url, size: size); checks += 1
        let handle = try FileHandle(forReadingFrom: url)
        let header = try handle.read(upToCount: 100)!
        try handle.close()
        try NativeBackupFile.validateHeader(header, size: size); checks += 1
        var bad = header; bad[0] = 0
        reject { try NativeBackupFile.validateHeader(bad, size: size) }
        bad = header; bad[16] = 0; bad[17] = 3
        reject { try NativeBackupFile.validateHeader(bad, size: size) }
        reject { try NativeBackupFile.validateHeader(header, size: size-512) }
        reject { try NativeBackupFile.validate(url, size: size-512) }
        let temporary = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: temporary) }
        try FileManager.default.createSymbolicLink(at: temporary, withDestinationURL: url)
        reject { try NativeBackupFile.validate(temporary, size: size) }
        print("iOS backup file admission: \(checks) contracts PASS (Foundation, real SQLite)")
    }
}
