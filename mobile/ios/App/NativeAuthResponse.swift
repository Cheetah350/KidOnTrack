import Foundation
import CoreFoundation

/// The signed UI and the native vault must agree on the successful identity.
/// Canonicalize the validated object, rather than forwarding independently
/// parsed or differently encoded input to the JavaScript JSON parser.
enum NativeAuthResponse {
    enum Failure: Error { case invalid }
    static let maxBytes = 128 * 1024
    private static func boolean(_ value: Any?) -> Bool? {
        guard let n = value as? NSNumber, CFGetTypeID(n) == CFBooleanGetTypeID() else { return nil }
        return n.boolValue
    }
    static func canonical(path: String, status: Int, type: String, data: Data) throws -> Data {
        guard ["/api/login", "/api/pairing/redeem"].contains(path), status == 200,
              type.components(separatedBy: ";")[0].trimmingCharacters(in: .whitespaces).lowercased() == "application/json",
              (1...maxBytes).contains(data.count), String(data: data, encoding: .utf8) != nil,
              let body = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let user = body["user"] as? [String: Any], let id = user["id"] as? NSNumber,
              CFGetTypeID(id) != CFBooleanGetTypeID(), id.doubleValue.isFinite,
              id.doubleValue >= 1, id.doubleValue <= 9_007_199_254_740_991,
              id.doubleValue.rounded(.towardZero) == id.doubleValue,
              let role = user["role"] as? String, ["child", "parent"].contains(role),
              let name = user["name"] as? String, !name.isEmpty,
              let language = user["language"] as? String,
              language.range(of: #"\A[a-z]{2}\z"#, options: .regularExpression) != nil,
              let today = body["today"] as? String,
              today.range(of: #"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\z"#, options: .regularExpression) != nil else { throw Failure.invalid }
        let scoped = boolean(user["scoped"]), paired = boolean(body["paired"])
        guard (user["scoped"] == nil || scoped != nil), (scoped != true || role == "parent"),
              (body["paired"] == nil || paired != nil) else { throw Failure.invalid }
        if path == "/api/pairing/redeem" {
            guard paired == true, scoped != true else { throw Failure.invalid }
        } else {
            guard paired != true else { throw Failure.invalid }
        }
        let canonical = try JSONSerialization.data(withJSONObject: body, options: [.sortedKeys, .withoutEscapingSlashes])
        guard canonical.count <= maxBytes else { throw Failure.invalid }
        return canonical
    }
}
