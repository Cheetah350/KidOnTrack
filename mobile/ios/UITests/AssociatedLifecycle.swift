import XCTest
import Foundation

// A real UI test of the signed app. The separate hosted runner controls only
// its synthetic HTTPS listener and parent account; it never injects a session.
final class AssociatedLifecycle: XCTestCase {
    @MainActor private func waitFor(_ label: String, timeout: TimeInterval = 90,
                                    _ condition: () -> Bool) async throws {
        let deadline = ProcessInfo.processInfo.systemUptime + timeout
        repeat {
            if condition() { return }
            try await Task.sleep(nanoseconds: 300_000_000)
        } while ProcessInfo.processInfo.systemUptime < deadline
        XCTFail(label)
        throw NSError(domain: "Q2UITest", code: 1)
    }

    @MainActor private func checked(_ element: XCUIElement) -> Bool? {
        if let number = element.value as? NSNumber {
            if number.intValue == 0 { return false }
            if number.intValue == 1 { return true }
        }
        switch (element.value as? String)?.lowercased() {
        case "1", "checked", "on": return true
        case "0", "unchecked", "off": return false
        default: return nil
        }
    }

    @MainActor private func offlineTask(_ web: XCUIElement) -> XCUIElement? {
        let predicate = NSPredicate(format: "label == %@", "Q2 routine")
        let candidates = [web.checkBoxes, web.switches, web.buttons, web.otherElements]
            .flatMap { $0.matching(predicate).allElementsBoundByIndex }
            .filter { $0.exists && checked($0) != nil }
        return candidates.count == 1 ? candidates[0] : nil
    }

    @MainActor func testLifecycle() async throws {
        continueAfterFailure = false
        let env = ProcessInfo.processInfo.environment
        let invitation = try XCTUnwrap(env["KOT_Q2_INVITATION"])
        let control = try XCTUnwrap(env["KOT_Q2_CONTROL"])
        let nonce = try XCTUnwrap(env["KOT_Q2_NONCE"])
        XCTAssertNotNil(invitation.range(of: #"\Ahttps://127\.0\.0\.1:[0-9]{1,5}/#pair=[A-Za-z0-9_-]{43}\z"#, options: .regularExpression))
        XCTAssertNotNil(control.range(of: #"\Ahttps://127\.0\.0\.1:[0-9]{1,5}\z"#, options: .regularExpression))
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 30
        config.timeoutIntervalForResource = 35
        let session = URLSession(configuration: config)
        defer { session.invalidateAndCancel() }
        func checkpoint(_ name: String) async throws {
            var request = URLRequest(url: try XCTUnwrap(URL(string: control + "/" + name)))
            request.httpMethod = "POST"
            request.setValue(nonce, forHTTPHeaderField: "X-Kot-Phase")
            let (_, response) = try await session.data(for: request)
            XCTAssertEqual((response as? HTTPURLResponse)?.statusCode, 204, "Synthetic fixture phase: " + name)
        }
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        func stop() {
            app.terminate()
            XCTAssertEqual(app.state, .notRunning, "Actual application process must terminate")
        }
        func launch() { app.launch(); XCTAssertEqual(app.state, .runningForeground) }
        defer { if app.state != .notRunning { app.terminate() } }
        launch()
        let address = app.textFields["HTTPS address or invitation link"]
        try await waitFor("Native connection form") { address.exists && address.isHittable }
        address.tap()
        address.typeText(invitation)
        let connect = app.buttons["Connect"].firstMatch
        if connect.isHittable { connect.tap() } else { address.typeText("\n") }
        let web = app.webViews.firstMatch
        let pair = web.buttons["Pair"].firstMatch
        try await waitFor("Real signed pairing form") { pair.exists && pair.isHittable }
        pair.tap()
        let online = web.buttons.matching(NSPredicate(format: "label BEGINSWITH %@ AND label ENDSWITH %@", "Complete", "Q2 routine")).firstMatch
        try await waitFor("Associated child dashboard") { online.exists && online.isEnabled }
        XCTAssertFalse(web.staticTexts["Other private routine"].exists)
        // The parent verifies the actual acknowledgement of a delivered window
        // before any network interruption. No arbitrary delay substitutes for it.
        try await checkpoint("associated")
        stop()
        try await checkpoint("offline")
        launch()
        try await waitFor("Cold-start with no listening family server") {
            self.offlineTask(web).map { self.checked($0) == false && $0.isEnabled } == true &&
            web.staticTexts["0 pending change(s)"].exists
        }
        let task = try XCTUnwrap(offlineTask(web))
        task.tap()
        try await waitFor("Local completion queued") {
            self.offlineTask(web).map { self.checked($0) == true } == true &&
            web.staticTexts["1 pending change(s)"].exists
        }
        stop()
        try await checkpoint("persist")
        launch()
        try await waitFor("Completion and queue retained after process restart") {
            self.offlineTask(web).map { self.checked($0) == true } == true &&
            web.staticTexts["1 pending change(s)"].exists
        }
        stop()
        try await checkpoint("reconnect")
        launch()
        let completed = web.buttons.matching(NSPredicate(format: "label BEGINSWITH %@ AND label ENDSWITH %@", "Cancel", "Q2 routine")).firstMatch
        try await waitFor("Automatic replay and refreshed online dashboard") { completed.exists && completed.isEnabled }
        // Stop before revocation so the subsequent 401 is a genuine cold start.
        stop()
        try await checkpoint("revoke")
        launch()
        let login = web.textFields["Username"].firstMatch
        try await waitFor("Revoked account login") { login.exists && !completed.exists && self.offlineTask(web) == nil }
        stop()
        try await checkpoint("revokedOffline")
        launch()
        try await waitFor("Revocation persists with server stopped") {
            login.exists && !completed.exists && self.offlineTask(web) == nil && !web.staticTexts["Q2 routine"].exists
        }
        stop()
        try await checkpoint("finished")
    }
}
