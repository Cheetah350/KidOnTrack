import Foundation

/// A pending migration credential, stored only in a separate device-only
/// Keychain item. Never use it to start the renderer or replay offline grants.
struct NativeRecoveryRecord: Codable {
    let profile: String
    let originHash: String
    let id: Int
    let role: String
    let session: NativeShellPolicy.Session

    func validBinding(profile: String, originHash: String) -> Bool {
        self.profile == profile && UUID(uuidString: profile)?.uuidString.lowercased() == profile &&
        self.originHash == originHash && originHash.range(of: #"\A[a-f0-9]{64}\z"#, options: .regularExpression) != nil &&
        (1...9_007_199_254_740_991).contains(id) && ["parent", "child"].contains(role) &&
        NativeShellPolicy.Session.validToken(session.value)
    }

    func matches(profile: String, originHash: String, id: Int, role: String) -> Bool {
        validBinding(profile: profile, originHash: originHash) && self.id == id && self.role == role
    }
}
