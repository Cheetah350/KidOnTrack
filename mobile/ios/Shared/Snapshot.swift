import Foundation

struct Snapshot: Codable {
    static let maxAge: TimeInterval = 86_400
    static let reminderLead: TimeInterval = 300
    private static let store = UserDefaults(suiteName: "group.org.kidontrack.app")

    let done: Int
    let total: Int
    let next: TimeInterval
    let saved: TimeInterval
    let validUntil: TimeInterval
    let language: String?

    func isFresh(at now: TimeInterval) -> Bool {
        done >= 0 && total >= done && total <= 5000 && next >= 0
            && saved > 0 && saved <= now && validUntil > now && validUntil - saved <= Self.maxAge
            && next <= saved + 2 * Self.maxAge
    }

    func reminderDelay(at now: TimeInterval) -> TimeInterval? {
        let delay = max(1, next - now - Self.reminderLead)
        guard isFresh(at: now), next > now + delay, now + delay < validUntil else {
            return nil
        }
        return delay
    }

    static func load(at date: Date = Date()) -> Snapshot? {
        guard let data = store?.data(forKey: "snapshot"),
              let snapshot = try? JSONDecoder().decode(Snapshot.self, from: data),
              snapshot.isFresh(at: date.timeIntervalSince1970) else {
            return nil
        }
        return snapshot
    }

    func save() {
        if let data = try? JSONEncoder().encode(self) {
            Self.store?.set(data, forKey: "snapshot")
        }
    }

    static func clear() {
        store?.removeObject(forKey: "snapshot")
    }
}
