import Foundation

struct Snapshot: Codable {
    static let maxAge: TimeInterval = 86_400
    static let reminderLead: TimeInterval = 300
    static let snoozeInterval: TimeInterval = 60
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

    func canNotify(at now: TimeInterval) -> Bool {
        isFresh(at: now) && next > now && next - now <= Self.reminderLead
    }

    func snoozeDelay(at now: TimeInterval) -> TimeInterval? {
        guard canNotify(at: now), next - now > Self.snoozeInterval,
              validUntil - now > Self.snoozeInterval else { return nil }
        return Self.snoozeInterval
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

/** Local notification identity; no event or account details. */
struct DepartureReminder: Codable {
    let departure: TimeInterval
    let target: TimeInterval
    let token: String
    let repeated: Bool
    var suppressed = false

    var identifier: String { "departure-" + token }

    func isValid(for snapshot: Snapshot, at now: TimeInterval) -> Bool {
        !suppressed && UUID(uuidString: token) != nil && snapshot.isFresh(at: now)
            && departure == snapshot.next && departure > now && target > 0
            && target < departure && target < snapshot.validUntil
    }

    func canPresent(for snapshot: Snapshot, at now: TimeInterval) -> Bool {
        isValid(for: snapshot, at: now) && snapshot.canNotify(at: now) && now >= target
    }

    func acceptsSnooze(_ identifier: String, for snapshot: Snapshot, at now: TimeInterval) -> Bool {
        !repeated && identifier == self.identifier && canPresent(for: snapshot, at: now)
            && snapshot.snoozeDelay(at: now) != nil
    }
}
