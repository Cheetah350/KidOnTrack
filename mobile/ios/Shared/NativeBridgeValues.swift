import Foundation
import CoreFoundation

/// Foundation bridges JSON booleans and numbers through NSNumber. Do not
/// accept a boolean as an account ID, count or timestamp, or vice versa.
enum NativeBridgeValues {
    static func boolean(_ raw: Any?) -> Bool? {
        guard let value = raw as? NSNumber, CFGetTypeID(value) == CFBooleanGetTypeID() else { return nil }
        return value.boolValue
    }

    static func integer(_ raw: Any?, maximum: Int = 9_007_199_254_740_991) -> Int? {
        guard let value = raw as? NSNumber, CFGetTypeID(value) != CFBooleanGetTypeID() else { return nil }
        let n = value.doubleValue
        guard n.isFinite, n >= 0, n <= Double(maximum), n.rounded(.towardZero) == n else { return nil }
        return Int(n)
    }

    static func identity(_ raw: Any?) -> (id: Int, role: String)? {
        guard let user = raw as? [String: Any], let id = integer(user["id"]), id > 0,
              let role = user["role"] as? String, ["child", "parent"].contains(role),
              user["scoped"] == nil || boolean(user["scoped"]) == false else { return nil }
        return (id, role)
    }

    static func migrationAccount(_ response: [String: Any], expected: [String: Any]?) -> Bool {
        guard boolean(response["secure_cookie"]) == true, let actual = identity(response["user"]) else { return false }
        if let expected {
            guard let saved = identity(expected), saved.id == actual.id, saved.role == actual.role,
                  actual.role != "child" || boolean(response["paired"]) == true else { return false }
        }
        return true
    }

    static func snapshot(_ raw: [String: Any], now: TimeInterval) -> Snapshot? {
        guard Set(raw.keys) == ["type", "done", "total", "next", "valid_until", "language"],
              raw["type"] as? String == "snapshot", let done = integer(raw["done"], maximum: 5000),
              let total = integer(raw["total"], maximum: 5000), let next = integer(raw["next"]),
              let until = integer(raw["valid_until"]), let language = raw["language"] as? String,
              language.utf8.count == 2, language.utf8.allSatisfy({ (97...122).contains($0) }) else { return nil }
        let snapshot = Snapshot(done: done, total: total, next: Double(next) / 1000,
                                saved: now, validUntil: Double(until) / 1000, language: language)
        return snapshot.isFresh(at: now) ? snapshot : nil
    }
}
