import Foundation
import UserNotifications

enum LocalReminders {
    private static let identifier = "departure"
    private static let center = UNUserNotificationCenter.current()
    private static let scheduledKey = "scheduledDeparture"

    static func schedule(_ snapshot: Snapshot?) {
        guard UserDefaults.standard.bool(forKey: "localNotifications"),
              let snapshot,
              let delay = snapshot.reminderDelay(at: Date().timeIntervalSince1970) else {
            cancel()
            return
        }
        guard UserDefaults.standard.double(forKey: scheduledKey) != snapshot.next else { return }
        cancel()
        UserDefaults.standard.set(snapshot.next, forKey: scheduledKey)

        let body = UNMutableNotificationContent()
        body.title = "KidOnTrack"
        let bundle = notificationBundle(language: snapshot.language)
        body.body = bundle.localizedString(forKey: "Departure soon", value: nil, table: nil)
        body.sound = .default
        let request = UNNotificationRequest(identifier: identifier, content: body,
            trigger: UNTimeIntervalNotificationTrigger(timeInterval: delay, repeats: false))
        center.add(request) { error in
            if error != nil {
                DispatchQueue.main.async {
                    if UserDefaults.standard.double(forKey: scheduledKey) == snapshot.next {
                        UserDefaults.standard.removeObject(forKey: scheduledKey)
                    }
                }
            }
        }
    }

    static func cancel() {
        center.removePendingNotificationRequests(withIdentifiers: [identifier])
        center.removeDeliveredNotifications(withIdentifiers: [identifier])
        UserDefaults.standard.removeObject(forKey: scheduledKey)
    }

    private static func notificationBundle(language: String?) -> Bundle {
        guard let language, language.range(of: "^[a-z]{2}$", options: .regularExpression) != nil,
              let path = Bundle.main.path(forResource: language, ofType: "lproj"),
              let bundle = Bundle(path: path) else {
            return .main
        }
        return bundle
    }
}
