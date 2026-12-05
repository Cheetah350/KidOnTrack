import Foundation
import UserNotifications
import UIKit

/** All scheduling and state transitions run on the main queue. */
enum LocalReminders {
    private static let legacyIdentifier = "departure"
    private static let legacyKey = "scheduledDeparture"
    private static let recordKey = "departureReminderV2"
    private static let snoozeAction = "kot.departure.snooze"
    private static let center = UNUserNotificationCenter.current()
    private static let store = UserDefaults.standard
    private static let titles = ["en": "In 1 min", "fr": "Dans 1 min", "nl": "Over 1 min", "de": "In 1 Min."]

    static func configure() {
        let categories = titles.map { language, title in
            UNNotificationCategory(identifier: category(language),
                actions: [UNNotificationAction(identifier: snoozeAction, title: title, options: [])],
                intentIdentifiers: [], options: [])
        }
        center.setNotificationCategories(Set(categories))
        cleanOrphans()
    }

    private static func category(_ language: String?) -> String {
        let selected = language.flatMap { titles[$0] == nil ? nil : $0 } ?? "en"
        return "kot.departure." + selected
    }

    private static var enabled: Bool {
        store.bool(forKey: "localNotifications") && !store.bool(forKey: "erasing")
            && !(store.string(forKey: "origin") ?? "").isEmpty
    }

    private static func record() -> DepartureReminder? {
        guard let data = store.data(forKey: recordKey) else { return nil }
        return try? JSONDecoder().decode(DepartureReminder.self, from: data)
    }

    @discardableResult
    private static func save(_ value: DepartureReminder) -> Bool {
        guard let data = try? JSONEncoder().encode(value) else { return false }
        store.set(data, forKey: recordKey)
        return true
    }

    private static func remove(_ identifier: String) {
        center.removePendingNotificationRequests(withIdentifiers: [identifier])
        center.removeDeliveredNotifications(withIdentifiers: [identifier])
    }

    private static func cleanOrphans() {
        // Select only native departure requests. Re-evaluate the active
        // identifier on the main queue so a concurrent new plan is retained.
        center.getPendingNotificationRequests { requests in
            DispatchQueue.main.async {
                let active = record().flatMap { $0.suppressed ? nil : $0.identifier }
                let stale = requests.map(\.identifier).filter {
                    ($0 == legacyIdentifier || $0.hasPrefix("departure-")) && $0 != active
                }
                center.removePendingNotificationRequests(withIdentifiers: stale)
            }
        }
        center.getDeliveredNotifications { notifications in
            DispatchQueue.main.async {
                let active = record().flatMap { $0.suppressed ? nil : $0.identifier }
                let stale = notifications.map { $0.request.identifier }.filter {
                    ($0 == legacyIdentifier || $0.hasPrefix("departure-")) && $0 != active
                }
                center.removeDeliveredNotifications(withIdentifiers: stale)
            }
        }
    }

    static func cancel() {
        if let prior = record() { remove(prior.identifier) }
        remove(legacyIdentifier)
        store.removeObject(forKey: recordKey)
        store.removeObject(forKey: legacyKey)
        cleanOrphans()
    }

    static func schedule(_ snapshot: Snapshot?) {
        let now = Date().timeIntervalSince1970
        guard enabled, let snapshot, snapshot.isFresh(at: now), snapshot.next > now else {
            cancel()
            return
        }
        if var prior = record(), prior.departure == snapshot.next {
            // A refreshed, shorter window must cancel the old alarm. Keep a
            // suppressed marker to avoid reissuing an uncertain delivered one.
            if !prior.suppressed && !prior.isValid(for: snapshot, at: now) {
                prior.suppressed = true
                _ = save(prior)
                remove(prior.identifier)
            }
            return
        }
        let legacy = store.double(forKey: legacyKey)
        cancel()
        // The old shell did not persist notification identity or target.
        // Conservatively do not repeat a possibly delivered reminder on upgrade.
        if legacy == snapshot.next {
            _ = save(DepartureReminder(departure: snapshot.next, target: now,
                token: UUID().uuidString, repeated: false, suppressed: true))
            return
        }
        guard let delay = snapshot.reminderDelay(at: now) else { return }
        let plan = DepartureReminder(departure: snapshot.next, target: now + delay,
            token: UUID().uuidString, repeated: false)
        guard save(plan) else { return }
        submit(plan, snapshot: snapshot)
    }

    private static func submit(_ plan: DepartureReminder, snapshot: Snapshot) {
        let now = Date().timeIntervalSince1970
        let delay = max(1, plan.target - now)
        guard enabled, plan.isValid(for: snapshot, at: now),
              now + delay < snapshot.next, now + delay < snapshot.validUntil else {
            var stopped = plan
            stopped.suppressed = true
            _ = save(stopped)
            return
        }
        let body = UNMutableNotificationContent()
        body.title = "KidOnTrack"
        let bundle = notificationBundle(language: snapshot.language)
        body.body = bundle.localizedString(forKey: "Departure soon", value: nil, table: nil)
        body.sound = .default
        if !plan.repeated && snapshot.next - plan.target > Snapshot.snoozeInterval
            && snapshot.validUntil - plan.target > Snapshot.snoozeInterval {
            body.categoryIdentifier = category(snapshot.language)
        }
        let request = UNNotificationRequest(identifier: plan.identifier, content: body,
            trigger: UNTimeIntervalNotificationTrigger(timeInterval: delay, repeats: false))
        center.add(request) { error in
            DispatchQueue.main.async {
                guard let current = record(), current.token == plan.token, !current.suppressed, enabled else {
                    // A stale completion must not leave an orphaned request
                    // after reset or replacement by another departure.
                    remove(plan.identifier)
                    return
                }
                if error != nil {
                    if plan.repeated {
                        var stopped = plan
                        stopped.suppressed = true
                        _ = save(stopped)
                    } else { store.removeObject(forKey: recordKey) }
                }
            }
        }
    }

    static func shouldPresent(_ notification: UNNotification) -> Bool {
        let now = Date().timeIntervalSince1970
        guard enabled, let plan = record(), let snapshot = Snapshot.load(),
              notification.request.identifier == plan.identifier else { return false }
        return plan.canPresent(for: snapshot, at: now)
    }

    static func handle(_ response: UNNotificationResponse) {
        let now = Date().timeIntervalSince1970
        guard enabled, response.actionIdentifier == snoozeAction,
              let snapshot = Snapshot.load(), let prior = record(),
              prior.acceptsSnooze(response.notification.request.identifier, for: snapshot, at: now),
              let delay = snapshot.snoozeDelay(at: now) else { return }
        let repeatPlan = DepartureReminder(departure: snapshot.next, target: now + delay,
            token: UUID().uuidString, repeated: true)
        guard save(repeatPlan) else { return }
        remove(prior.identifier)
        submit(repeatPlan, snapshot: snapshot)
    }

    private static func notificationBundle(language: String?) -> Bundle {
        guard let language, language.range(of: "^[a-z]{2}$", options: .regularExpression) != nil,
              let path = Bundle.main.path(forResource: language, ofType: "lproj"),
              let bundle = Bundle(path: path) else {
            if let path = Bundle.main.path(forResource: "en", ofType: "lproj"), let english = Bundle(path: path) {
                return english
            }
            return .main
        }
        return bundle
    }
}

/** Retained by UIApplicationDelegateAdaptor, including background action launch. */
final class ReminderAppDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        LocalReminders.configure()
        return true
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        DispatchQueue.main.async {
            completionHandler(LocalReminders.shouldPresent(notification) ? [.banner, .list, .sound] : [])
        }
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        DispatchQueue.main.async {
            LocalReminders.handle(response)
            completionHandler()
        }
    }
}
