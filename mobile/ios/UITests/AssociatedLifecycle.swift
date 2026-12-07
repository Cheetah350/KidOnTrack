import XCTest
import Foundation

// A real UI test of the signed app. The separate hosted runner controls only
// its synthetic HTTPS listener and parent account; it never injects a session.
final class AssociatedLifecycle: XCTestCase {
    @MainActor private func waitFor(_ label: String, timeout: TimeInterval = 90,
                                    diagnostic: (() -> String)? = nil,
                                    _ condition: () -> Bool) async throws {
        let deadline = ProcessInfo.processInfo.systemUptime + timeout
        repeat {
            if condition() { return }
            try await Task.sleep(nanoseconds: 300_000_000)
        } while ProcessInfo.processInfo.systemUptime < deadline
        if let diagnostic { print("Q2 UI: diagnostic " + diagnostic()) }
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
        let labelData = Data(try XCTUnwrap(env["KOT_Q2_UI_LABELS"]).utf8)
        let labels = try JSONDecoder().decode([String: [String]].self, from: labelData)
        let pairLabels = try XCTUnwrap(labels["Associer"])
        let storageLabels = try XCTUnwrap(labels["offline_storage_error"])
        let loginLabels = try XCTUnwrap(labels["Identifiant"])
        XCTAssertTrue([pairLabels, storageLabels, loginLabels].allSatisfy { !$0.isEmpty && $0.count <= 34 })
        let token = String(invitation.suffix(43))
        let familyOrigin = String(invitation.dropLast(50)) // /#pair= + 43 characters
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
        // This uses ordinary simulator TLS, not a trust delegate. It cannot
        // create a session or prove the application's subsequent health probe.
        do {
            let healthURL = try XCTUnwrap(URL(string: familyOrigin + "/api/health"))
            let (bytes, response) = try await session.data(from: healthURL)
            let health = try JSONSerialization.jsonObject(with: bytes) as? [String: String]
            XCTAssertEqual((response as? HTTPURLResponse)?.statusCode, 200)
            XCTAssertTrue(response.url == healthURL && health?["application"] == "KidOnTrack" && health?["status"] == "ok")
        } catch {
            // NSError code only: never print a URL or invitation.
            XCTFail("Q2 TLS preflight failed (code=\((error as NSError).code))")
            throw NSError(domain: "Q2UITest", code: 2)
        }
        print("Q2 UI: TLS preflight passed")
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        func stop() {
            app.terminate()
            XCTAssertEqual(app.state, .notRunning, "Actual application process must terminate")
        }
        func launch() { app.launch(); XCTAssertEqual(app.state, .runningForeground) }
        defer { if app.state != .notRunning { app.terminate() } }
        launch()
        let address = app.textFields["kot-setup-address"]
        try await waitFor("Native connection form") { address.exists && address.isHittable }
        address.tap()
        address.typeText(invitation)
        // An equality assertion with a boolean avoids printing the invitation.
        XCTAssertTrue((address.value as? String) == invitation, "Native invitation input differs from fixture")
        print("Q2 UI: exact invitation entered")
        let connect = app.buttons["kot-setup-connect"]
        let go = app.keyboards.buttons["Go"].firstMatch
        if connect.isHittable && connect.isEnabled { connect.tap() }
        else if go.isHittable && go.isEnabled { go.tap() }
        else {
            // The software keyboard may cover the button. Scroll the actual
            // setup form, rather than assuming a newline submits the URL.
            let scroll = app.scrollViews.firstMatch
            if scroll.exists { scroll.swipeUp() }
            try await waitFor("Native Connect action", timeout: 10) { connect.isHittable && connect.isEnabled }
            connect.tap()
        }
        print("Q2 UI: connection submitted")
        let web = app.webViews.firstMatch
        let failures = ["invalid", "tls", "connection", "http", "nativeShell", "profile", "renderer"]
        try await waitFor("Native connection transition", timeout: 30, diagnostic: {
            "setup=\(address.exists), connect=\(connect.exists), web=\(web.exists), alerts=\(app.alerts.count)"
        }) {
            web.exists || failures.contains { app.staticTexts["kot-setup-" + $0].exists }
        }
        if !web.exists {
            let issue = failures.first { app.staticTexts["kot-setup-" + $0].exists } ?? "unknown"
            XCTFail("Q2 native setup failed: " + issue)
            throw NSError(domain: "Q2UITest", code: 3)
        }
        print("Q2 UI: WebView created")
        // The pre-login WebView can choose a different supported language
        // from the native UI. Require the exact prefilled invitation, not
        // merely any pairing button, and select only the translated action.
        let pairs = web.buttons.matching(NSPredicate(format: "label IN %@", pairLabels))
        let pair = pairs.firstMatch
        func nativeFailure() -> String? {
            failures.first { app.staticTexts["kot-web-" + $0].exists }
        }
        try await waitFor("Real signed pairing form with exact invitation", diagnostic: {
            let fields = web.textFields.allElementsBoundByIndex
            let storage = web.staticTexts.matching(NSPredicate(format: "label IN %@", storageLabels)).count
            let login = web.textFields.matching(NSPredicate(format: "label IN %@", loginLabels)).count
            return "fields=\(fields.count), exact=\(fields.filter { ($0.value as? String) == token }.count), buttons=\(pairs.count), storageError=\(storage), login=\(login), alerts=\(app.alerts.count)"
        }) {
            let fields = web.textFields.allElementsBoundByIndex
            return nativeFailure() != nil || (fields.filter { ($0.value as? String) == token }.count == 1 &&
                pairs.count == 1 && pair.isEnabled && pair.isHittable)
        }
        if let issue = nativeFailure() {
            XCTFail("Q2 signed WebView failed: " + issue)
            throw NSError(domain: "Q2UITest", code: 4)
        }
        print("Q2 UI: exact pairing form ready")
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
