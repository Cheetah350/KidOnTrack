import Foundation

@main struct RecoveryRecordContracts {
    static func main() throws {
        let profile = "12345678-1234-1234-1234-123456789abc", other = "12345678-1234-1234-1234-123456789abd"
        let origin = String(repeating: "a", count: 64), otherOrigin = String(repeating: "b", count: 64)
        let now = Date(timeIntervalSince1970: 100)
        let token = String(repeating: "t", count: 43)
        let candidate = NativeRecoveryRecord(profile: profile, originHash: origin, id: 3, role: "child",
            session: .init(value: token, expires: now.addingTimeInterval(60)))
        var checks = 0
        func check(_ ok: Bool) { precondition(ok); checks += 1 }
        check(candidate.matches(profile: profile, originHash: origin, id: 3, role: "child"))
        let data = try JSONEncoder().encode(candidate)
        check(data.count <= 1024)
        let restarted = try JSONDecoder().decode(NativeRecoveryRecord.self, from: data)
        check(restarted.matches(profile: profile, originHash: origin, id: 3, role: "child"))
        check(restarted.session == candidate.session)
        check(!restarted.matches(profile: other, originHash: origin, id: 3, role: "child"))
        check(!restarted.matches(profile: profile, originHash: otherOrigin, id: 3, role: "child"))
        check(!restarted.matches(profile: profile, originHash: origin, id: 4, role: "child"))
        check(!restarted.matches(profile: profile, originHash: origin, id: 3, role: "parent"))
        check(restarted.session.valid(at: now))
        check(!restarted.session.valid(at: now.addingTimeInterval(60)))
        for (id, role, value): (Int, String, String) in [(0, "child", token), (9_007_199_254_740_992, "child", token), (3, "guest", token), (3, "child", "invalid")] {
            let bad = NativeRecoveryRecord(profile: profile, originHash: origin, id: id, role: role, session: .init(value: value, expires: now))
            check(!bad.validBinding(profile: profile, originHash: origin))
        }
        print("iOS recovery record binding: \(checks) contracts PASS (Foundation, not Keychain)")
    }
}
