import Foundation

@main struct AuthResponseContracts {
    static func main() throws {
        let login = "/api/login", pair = "/api/pairing/redeem", json = "application/json"
        let sample = #"{"user":{"id":3,"role":"child","name":"Example","language":"fr"},"today":"2026-12-05"}"#
        let scoped = #"{"user":{"id":4,"role":"parent","name":"Example","language":"nl","scoped":true},"today":"2026-12-05"}"#
        let paired = #"{"user":{"id":3,"role":"child","name":"Example","language":"fr"},"today":"2026-12-05","paired":true}"#
        let canonical = NativeAuthResponse.canonical
        var checks = 0
        func accept(_ path: String, _ raw: String) throws {
            let output = try canonical(path, 200, json, Data(raw.utf8))
            let expected = try JSONSerialization.jsonObject(with: Data(raw.utf8)) as! NSDictionary
            let actual = try JSONSerialization.jsonObject(with: output) as! NSDictionary
            precondition(expected == actual); checks += 1
        }
        func reject(_ path: String, _ status: Int, _ type: String, _ data: Data) {
            do { _ = try canonical(path, status, type, data); fatalError("accepted invalid auth response") }
            catch { checks += 1 }
        }
        try accept(login, sample); try accept(login, scoped); try accept(pair, paired)
        try accept(pair, paired.replacingOccurrences(of: "\"child\"", with: "\"parent\""))
        for raw in ["", "{", "{}", "[]", sample + "{}", sample.replacingOccurrences(of: "\"id\":3", with: "\"id\":true"),
                    sample.replacingOccurrences(of: "\"id\":3", with: "\"id\":\"3\""),
                    sample.replacingOccurrences(of: "\"id\":3", with: "\"id\":3.5"),
                    sample.replacingOccurrences(of: "\"id\":3", with: "\"id\":9007199254740992"),
                    sample.replacingOccurrences(of: "\"id\":3", with: "\"id\":0"),
                    sample.replacingOccurrences(of: "\"child\"", with: "\"guest\""),
                    sample.replacingOccurrences(of: "\"language\":\"fr\"", with: "\"language\":null"),
                    sample.replacingOccurrences(of: "\"name\":\"Example\"", with: "\"name\":\"\""),
                    sample.replacingOccurrences(of: "\"today\":\"2026-12-05\"", with: "\"today\":false"),
                    sample.replacingOccurrences(of: "\"role\":\"child\"", with: "\"role\":\"child\",\"scoped\":true"),
                    scoped.replacingOccurrences(of: "\"scoped\":true", with: "\"scoped\":1"), paired] {
            reject(login, 200, json, Data(raw.utf8))
        }
        reject(pair, 200, json, Data(sample.utf8))
        reject(pair, 200, json, Data(paired.replacingOccurrences(of: "\"paired\":true", with: "\"paired\":1").utf8))
        reject(pair, 200, json, Data(scoped.dropLast().utf8) + Data(",\"paired\":true}".utf8))
        reject(login, 201, json, Data(sample.utf8))
        reject(login, 204, json, Data())
        reject(login, 200, "text/html", Data(sample.utf8))
        reject(login, 200, json, Data([0xff, 0xfe, 0xff]))
        reject(login, 200, json, Data(repeating: 32, count: NativeAuthResponse.maxBytes + 1))
        print("iOS authentication response: \(checks) contracts PASS (Foundation)")
    }
}
