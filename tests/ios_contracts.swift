import Foundation

@main
enum NativeContracts {
    static func main() {
        let origin = "https://family.example.test"
        let token = String(repeating: "a", count: 43)
        precondition(PrivateOrigin.invitation(origin + "/#pair=" + token)?.absoluteString == origin + "/#pair=" + token)
        precondition(PrivateOrigin.health(PrivateOrigin.invitation(origin + "/#pair=" + token)!)?.absoluteString == origin + "/api/health")
        precondition(PrivateOrigin.discoveryHint("https://192.168.20.2:8443", resolved: "192.168.20.2", port: 8443) == "https://192.168.20.2:8443")
        precondition(PrivateOrigin.discoveryHint("https://family.home.arpa", resolved: "10.0.0.2", port: 443) == "https://family.home.arpa")
        precondition(PrivateOrigin.discoveryHint("https://192.168.20.3", resolved: "192.168.20.2", port: 443) == nil)
        precondition(PrivateOrigin.discoveryHint("https://family.local", resolved: "8.8.8.8", port: 443) == nil)
        precondition(PrivateOrigin.discoveryHint("https://family.local", resolved: "10.0.0.2", port: 8443) == nil)
        precondition(PrivateOrigin.discoveryHint(origin, resolved: "10.0.0.2", port: 443) == nil)
        precondition(PrivateOrigin.discoveryHint("https://family.local/#pair=" + token, resolved: "10.0.0.2", port: 443) == nil)
        precondition(PrivateOrigin.invitation("http://family.example.test") == nil)
        precondition(PrivateOrigin.invitation(origin + "/unrelated") == nil)
        precondition(PrivateOrigin.invitation(origin + "/?token=private") == nil)

        let now: TimeInterval = 2_000_000_000
        let upcoming = Snapshot(done: 1, total: 3, next: now + 900, saved: now, validUntil: now + Snapshot.maxAge, language: "fr")
        precondition(upcoming.isFresh(at: now))
        precondition(upcoming.reminderDelay(at: now) == 600)
        precondition(!upcoming.isFresh(at: now - 1))
        precondition(!upcoming.isFresh(at: now + Snapshot.maxAge))
        precondition(upcoming.reminderDelay(at: now + 901) == nil)
        let invalid = Snapshot(done: 2, total: 1, next: 0, saved: now, validUntil: now + 100, language: "nl")
        precondition(!invalid.isFresh(at: now))
        let expiring = Snapshot(done: 1, total: 3, next: now + 600, saved: now, validUntil: now + 200, language: nil)
        precondition(expiring.isFresh(at: now))
        precondition(!expiring.isFresh(at: now + 200))
        precondition(expiring.reminderDelay(at: now) == nil)
        let imminent = Snapshot(done: 1, total: 3, next: now + 350, saved: now, validUntil: now + 200, language: nil)
        precondition(imminent.reminderDelay(at: now) == 50)
        precondition(imminent.reminderDelay(at: now + 200) == nil)
        let tooLong = Snapshot(done: 1, total: 3, next: 0, saved: now, validUntil: now + Snapshot.maxAge + 1, language: nil)
        precondition(!tooLong.isFresh(at: now))
        let legacy = Data(#"{"done":1,"total":3,"next":0,"saved":2000000000}"#.utf8)
        precondition((try? JSONDecoder().decode(Snapshot.self, from: legacy)) == nil)
        precondition(NativeWebFailure.classify(URLError(.cancelled)) == nil)
        precondition(NativeWebFailure.classify(URLError(.serverCertificateUntrusted)) == .tls)
        precondition(NativeWebFailure.classify(URLError(.serverCertificateHasBadDate)) == .tls)
        precondition(NativeWebFailure.classify(URLError(.secureConnectionFailed)) == .tls)
        precondition(NativeWebFailure.classify(URLError(.notConnectedToInternet)) == .connection)
        precondition(NativeWebFailure.classify(NSError(domain: "Synthetic", code: NSURLErrorCancelled)) == .connection)
        precondition(NativeWebFailure.httpStatus(200) == nil)
        precondition(NativeWebFailure.httpStatus(304) == nil)
        precondition(NativeWebFailure.httpStatus(404) == .http)
        precondition(NativeWebFailure.httpStatus(503) == .http)
        print("Native contracts passed")
    }
}
