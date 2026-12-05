import Foundation

@main enum BridgeValuesContracts {
    static func main() throws {
        let now: TimeInterval = 2_000_000_000
        let raw: [String: Any] = ["type": "snapshot", "done": 1, "total": 3,
            "next": 2_000_000_300_000.0, "valid_until": 2_000_000_600_000.0, "language": "fr"]
        let valid = NativeBridgeValues.snapshot(raw, now: now)
        precondition(valid?.done == 1 && valid?.next == now + 300 && valid?.language == "fr")
        var rejected = 0
        for (key, value) in [("done", true as Any), ("total", false as Any), ("done", 1.5 as Any),
                             ("total", 5001 as Any), ("done", -1 as Any), ("done", "1" as Any),
                             ("next", Double.infinity as Any), ("valid_until", true as Any),
                             ("valid_until", now * 1000 as Any), ("language", "../en" as Any),
                             ("next", 9_007_199_254_740_992.0 as Any), ("unexpected", 1 as Any)] {
            var candidate = raw; candidate[key] = value
            precondition(NativeBridgeValues.snapshot(candidate, now: now) == nil)
            rejected += 1
        }
        var missing = raw; missing.removeValue(forKey: "valid_until")
        precondition(NativeBridgeValues.snapshot(missing, now: now) == nil)
        rejected += 1
        let account: [String: Any] = ["id": 1, "role": "child"]
        let response: [String: Any] = ["secure_cookie": true, "paired": true, "user": account]
        precondition(NativeBridgeValues.migrationAccount(response, expected: account))
        var bad: [String: Any] = response
        for (key, value) in [("secure_cookie", 1 as Any), ("paired", 1 as Any), ("paired", false as Any),
                            ("user", ["id": true, "role": "child"] as Any),
                            ("user", ["id": 2, "role": "child"] as Any),
                            ("user", ["id": 1, "role": "parent"] as Any),
                            ("user", ["id": 1, "role": "child", "scoped": 0] as Any),
                            ("user", ["id": 1, "role": "child", "scoped": true] as Any)] {
            bad = response; bad[key] = value
            precondition(!NativeBridgeValues.migrationAccount(bad, expected: account)); rejected += 1
        }
        precondition(!NativeBridgeValues.migrationAccount(response, expected: ["id": true, "role": "child"]))
        rejected += 1
        let json = try JSONSerialization.jsonObject(with: Data(#"{"secure_cookie":true,"paired":true,"user":{"id":1,"role":"child"}}"#.utf8)) as! [String: Any]
        precondition(NativeBridgeValues.migrationAccount(json, expected: account))
        print("Native bridge values: 3 positive and \(rejected) rejection contracts passed")
    }
}
