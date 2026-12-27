import XCTest
import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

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
        AssociatedUIContract.checkedValue(element.value)
    }

    // WebKit can expose aria-pressed buttons as a different accessibility
    // control type. Never substitute a static task title for the action.
    @MainActor private func taskControls(_ web: XCUIElement, labels: Set<String>, requiresState: Bool = false) -> [XCUIElement] {
        let candidates = web.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS %@", "Q2 routine"))
            .allElementsBoundByIndex.filter {
                $0.exists && labels.contains(AssociatedUIContract.normalized($0.label)) &&
                    (!requiresState || checked($0) != nil)
            }
        let controls = candidates.filter { [.button, .checkBox, .switch].contains($0.elementType) }
        // WebKit sometimes uses Other for ARIA controls. Accept only an
        // exact accessible action name, never a staticText or generic title.
        return controls.isEmpty ? candidates.filter { $0.elementType == .other } : controls
    }

    @MainActor private func offlineTask(_ web: XCUIElement) -> XCUIElement? {
        let controls = taskControls(web, labels: ["Q2 routine"], requiresState: true)
        return controls.count == 1 ? controls[0] : nil
    }

    @MainActor private func matchingText(_ web: XCUIElement, labels: Set<String>) -> [XCUIElement] {
        web.staticTexts.allElementsBoundByIndex.filter {
            $0.exists && labels.contains(AssociatedUIContract.normalized($0.label))
        }
    }

    @MainActor private func containsTitle(_ web: XCUIElement, _ title: String) -> Bool {
        web.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", title)).count > 0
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
        let completeLabels = try XCTUnwrap(labels["Terminer"])
        let cancelLabels = try XCTUnwrap(labels["Annuler"])
        let pendingLabels = try XCTUnwrap(labels["pending_sync"])
        let passwordLabels = try XCTUnwrap(labels["Mot de passe"])
        XCTAssertTrue([pairLabels, storageLabels, loginLabels, completeLabels, cancelLabels, pendingLabels, passwordLabels]
            .allSatisfy { !$0.isEmpty && $0.count <= 34 })
        let openNames = AssociatedUIContract.actionLabels(completeLabels, title: "Q2 routine")
        let doneNames = AssociatedUIContract.actionLabels(cancelLabels, title: "Q2 routine")
        let zeroPending = AssociatedUIContract.pendingLabels(pendingLabels, count: 0)
        let onePending = AssociatedUIContract.pendingLabels(pendingLabels, count: 1)
        let token = String(invitation.suffix(43))
        let familyOrigin = String(invitation.dropLast(50)) // /#pair= + 43 characters
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 140
        config.timeoutIntervalForResource = 145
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
        XCTAssertTrue(app.buttons["kot-qr-scan"].exists && app.buttons["kot-qr-manual"].exists,
                      "Signed setup must offer scanning and manual QR input")
        XCTAssertFalse(app.buttons["kot-qr-approve"].exists, "Trust must never be preselected")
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
        func taskReady(_ names: Set<String>) -> Bool {
            let controls = taskControls(web, labels: names)
            return controls.count == 1 && controls[0].isEnabled
        }
        func pending(_ names: Set<String>) -> Bool { matchingText(web, labels: names).count == 1 }
        func loginReady() -> Bool {
            web.textFields.matching(NSPredicate(format: "label IN %@", loginLabels)).count == 1 &&
            web.secureTextFields.matching(NSPredicate(format: "label IN %@", passwordLabels)).count == 1
        }
        func privateDataAbsent() -> Bool {
            !containsTitle(web, "Q2 routine") && !containsTitle(web, "Other private routine")
        }
        func uiDiagnostic(_ phase: String) -> String {
            let online = taskControls(web, labels: openNames).count
            let completed = taskControls(web, labels: doneNames).count
            let offline = taskControls(web, labels: ["Q2 routine"]).count
            let pending = matchingText(web, labels: zeroPending.union(onePending)).count
            let title = web.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", "Q2 routine")).count
            let other = web.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", "Other private routine")).count
            let login = web.textFields.matching(NSPredicate(format: "label IN %@", loginLabels)).count
            return "phase=\(phase), online=\(online), completed=\(completed), offline=\(offline), pending=\(pending), title=\(title), other=\(other), login=\(login), native=\(nativeFailure() != nil), alerts=\(app.alerts.count)"
        }
        func requirePhase(_ label: String, _ phase: String, _ condition: () -> Bool) async throws {
            try await waitFor(label, diagnostic: { uiDiagnostic(phase) }) { nativeFailure() != nil || condition() }
            if let issue = nativeFailure() {
                XCTFail("Q2 signed WebView failed: " + issue)
                throw NSError(domain: "Q2UITest", code: 4)
            }
        }
        try await requirePhase("Associated child dashboard", "associate") { taskReady(openNames) }
        XCTAssertFalse(containsTitle(web, "Other private routine"))
        print("Q2 UI: associated dashboard ready")
        // The parent verifies the actual acknowledgement of a delivered window
        // before any network interruption. No arbitrary delay substitutes for it.
        try await checkpoint("associated")
        stop()
        try await checkpoint("offline")
        launch()
        try await requirePhase("Cold-start with no listening family server", "offline") {
            self.offlineTask(web).map { self.checked($0) == false && $0.isEnabled } == true && pending(zeroPending)
        }
        XCTAssertFalse(containsTitle(web, "Other private routine"))
        print("Q2 UI: offline task ready")
        // A task can be below the fold on a smaller simulator. Scroll only
        // the actual WebView, then re-resolve the unique checkbox.
        for _ in 0..<4 {
            if let task = offlineTask(web), task.isHittable { break }
            web.swipeUp()
        }
        let task = try XCTUnwrap(offlineTask(web))
        XCTAssertTrue(task.isHittable && task.isEnabled && checked(task) == false)
        task.tap()
        try await requirePhase("Local completion queued", "queue") {
            self.offlineTask(web).map { self.checked($0) == true } == true && pending(onePending)
        }
        print("Q2 UI: offline task queued")
        stop()
        try await checkpoint("persist")
        launch()
        try await requirePhase("Completion and queue retained after process restart", "persist") {
            self.offlineTask(web).map { self.checked($0) == true } == true && pending(onePending)
        }
        print("Q2 UI: offline task persisted")
        stop()
        for (phase, receipt) in [("recoverMarker", "marker recovery ready"),
                                 ("recoverCorrupt", "corruption recovery ready"),
                                 ("recoverEvicted", "eviction recovery ready")] {
            try await checkpoint(phase)
            launch()
            try await requirePhase("Recovered signed shell with pending completion", phase) {
                self.offlineTask(web).map { self.checked($0) == true } == true && pending(onePending)
            }
            XCTAssertFalse(containsTitle(web, "Other private routine"))
            print("Q2 UI: " + receipt)
            stop()
        }
        try await checkpoint("reconnect")
        launch()
        try await requirePhase("Automatic replay and refreshed online dashboard", "reconnect") { taskReady(doneNames) }
        XCTAssertFalse(containsTitle(web, "Other private routine"))
        print("Q2 UI: reconnected dashboard ready")
        // Confirm a new window delivery after the replay before testing undo.
        try await checkpoint("replayed")
        stop()
        try await checkpoint("undoOffline")
        launch()
        try await requirePhase("Completed task eligible for offline undo", "undoOffline") {
            self.offlineTask(web).map { self.checked($0) == true && $0.isEnabled } == true && pending(zeroPending)
        }
        for _ in 0..<4 {
            if let task = offlineTask(web), task.isHittable { break }
            web.swipeUp()
        }
        let undo = try XCTUnwrap(offlineTask(web))
        XCTAssertTrue(undo.isHittable && undo.isEnabled && checked(undo) == true)
        undo.tap()
        try await requirePhase("Offline undo queued without server", "undoQueue") {
            self.offlineTask(web).map { self.checked($0) == false } == true && pending(onePending)
        }
        print("Q2 UI: offline undo queued")
        stop()
        try await checkpoint("persistUndo")
        launch()
        try await requirePhase("Pending undo survives process restart", "persistUndo") {
            self.offlineTask(web).map { self.checked($0) == false } == true && pending(onePending)
        }
        print("Q2 UI: offline undo persisted")
        // Stop with a pending undo. The parent revokes before the client can reconnect.
        stop()
        try await checkpoint("revoke")
        launch()
        try await requirePhase("Revoked account login", "revoked") { loginReady() && privateDataAbsent() }
        print("Q2 UI: revoked login ready")
        stop()
        try await checkpoint("revokedOffline")
        launch()
        try await requirePhase("Revocation persists with server stopped", "revokedOffline") { loginReady() && privateDataAbsent() }
        print("Q2 UI: revoked offline login ready")
        stop()
        try await checkpoint("finished")
    }

    private enum ParentLeg: String { case prepare, persist, reconnect, switched }

    @MainActor func testParentLifecycle() async throws { try await parentLifecycle(.prepare) }
    @MainActor func testParentPersist() async throws { try await parentLifecycle(.persist) }
    @MainActor func testParentReconnect() async throws { try await parentLifecycle(.reconnect) }
    @MainActor func testParentSwitchedOffline() async throws { try await parentLifecycle(.switched) }

    // Each restart after the draft is entered uses a fresh XCTest invocation,
    // but the host keeps the same simulator, signed app and persistent profile.
    @MainActor private func parentLifecycle(_ leg: ParentLeg) async throws {
        continueAfterFailure = false
        let env = ProcessInfo.processInfo.environment
        let invitation = try XCTUnwrap(env["KOT_Q2_INVITATION"])
        let control = try XCTUnwrap(env["KOT_Q2_CONTROL"])
        let nonce = try XCTUnwrap(env["KOT_Q2_NONCE"])
        let switchToken = try XCTUnwrap(env["KOT_Q2_SWITCH_TOKEN"])
        let labels = try JSONDecoder().decode([String: [String]].self, from: Data(try XCTUnwrap(env["KOT_Q2_UI_LABELS"]).utf8))
        let pairLabels = try XCTUnwrap(labels["Associer"])
        XCTAssertNotNil(invitation.range(of: #"\Ahttps://127\.0\.0\.1:[0-9]{1,5}/#pair=[A-Za-z0-9_-]{43}\z"#, options: .regularExpression))
        XCTAssertNotNil(control.range(of: #"\Ahttps://127\.0\.0\.1:[0-9]{1,5}\z"#, options: .regularExpression))
        XCTAssertNotNil(switchToken.range(of: #"\A[A-Za-z0-9_-]{43}\z"#, options: .regularExpression))
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 140
        config.timeoutIntervalForResource = 145
        let session = URLSession(configuration: config)
        defer {
            session.invalidateAndCancel()
            print("Q2 parent UI: cleanupFinished")
        }
        func checkpoint(_ name: String) async throws {
            var request = URLRequest(url: try XCTUnwrap(URL(string: control + "/" + name)))
            request.httpMethod = "POST"
            request.setValue(nonce, forHTTPHeaderField: "X-Kot-Phase")
            do {
                let (_, response) = try await session.data(for: request)
                let status = (response as? HTTPURLResponse)?.statusCode
                print("Q2 parent checkpoint: " + name + " status=" + String(status ?? 0))
                XCTAssertEqual(status, 204, "Parent fixture phase: " + name)
                if name == "parentPersist", status == 204 { print("Q2 parent UI: persistHTTP204Verified") }
            } catch let error as URLError {
                print("Q2 parent checkpoint: " + name + " urlError=" + String(error.errorCode))
                throw error
            } catch {
                print("Q2 parent checkpoint: " + name + " otherError")
                throw error
            }
        }
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        func stop() {
            app.terminate()
            let state = app.state
            XCTAssertEqual(state, .notRunning)
            if state == .notRunning { print("Q2 parent UI: stopStateVerified") }
        }
        func launch() { app.launch(); XCTAssertEqual(app.state, .runningForeground) }
        defer {
            print("Q2 parent UI: cleanupEntered")
            if app.state != .notRunning { app.terminate() }
            print("Q2 parent UI: cleanupAppFinished")
        }
        let web = app.webViews.firstMatch
        let pair = web.buttons.matching(NSPredicate(format: "label IN %@", pairLabels)).firstMatch
        func familyVisible() -> Bool {
            web.exists && ["Q2 routine", "Other private routine"].allSatisfy { title in
                web.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", title)).firstMatch.exists
            }
        }
        func childControls(_ title: String, _ names: Set<String>) -> [XCUIElement] {
            web.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", title))
                .allElementsBoundByIndex.filter { $0.exists && [.button, .checkBox, .switch, .other].contains($0.elementType) && names.contains(AssociatedUIContract.normalized($0.label)) && ($0.elementType != .other || checked($0) != nil || AssociatedUIContract.normalized($0.label) != title) }
        }
        let phase = leg == .prepare ? "offline" : leg.rawValue
        // Launch exactly once in each continuation; do not pair or reset a
        // restored profile. The only setup is in the initial leg.
        print("Q2 parent UI: step " + phase + ".launch")
        launch()
        if leg == .prepare {
            let address = app.textFields["kot-setup-address"]
            try await waitFor("Parent native setup") { address.exists && address.isHittable }
            address.tap(); address.typeText(invitation)
            XCTAssertTrue((address.value as? String) == invitation, "Parent invitation input differs")
            let connect = app.buttons["kot-setup-connect"]
            let go = app.keyboards.buttons["Go"].firstMatch
            if connect.isHittable && connect.isEnabled { connect.tap() }
            else if go.isHittable && go.isEnabled { go.tap() }
            else {
                let scroll = app.scrollViews.firstMatch
                if scroll.exists { scroll.swipeUp() }
                try await waitFor("Parent Connect", timeout: 10) { connect.isHittable && connect.isEnabled }
                connect.tap()
            }
            let token = String(invitation.suffix(43))
            try await waitFor("Exact parent pairing form") {
                web.exists && web.textFields.allElementsBoundByIndex.filter { ($0.value as? String) == token }.count == 1 && pair.exists && pair.isEnabled && pair.isHittable
            }
            pair.tap()
            try await waitFor("Associated parent dashboard") { familyVisible() && web.buttons["Sign out"].exists }
            print("Q2 parent UI: parent associated UI")
            try await checkpoint("parentAssociated")
            stop(); try await checkpoint("parentOffline"); launch()
        } else {
            XCTAssertFalse(app.textFields["kot-setup-address"].firstMatch.exists, "Existing signed profile must not require setup")
        }
        // A WebKit accessibility tree may temporarily contain duplicate or
        // stale elements after relaunch. Queries used for existence checks
        // must never demand that XCTest resolve a unique element implicitly.
        let routine = web.links.matching(NSPredicate(format: "label == %@", "Routines")).firstMatch
        let today = web.links.matching(NSPredicate(format: "label == %@", "Today")).firstMatch
        let newRoutines = web.buttons.matching(NSPredicate(format: "label == %@", "+ New routine"))
        let newRoutine = newRoutines.firstMatch
        let fields = web.textFields.matching(NSPredicate(format: "label == %@", "Name"))
        let field = fields.firstMatch
        let saves = web.buttons.matching(NSPredicate(format: "label == %@", "Save"))
        let save = saves.firstMatch
        let cancels = web.buttons.matching(NSPredicate(format: "label == %@", "Cancel"))
        let cancel = cancels.firstMatch
        let childFilter = web.staticTexts.matching(NSPredicate(format: "label == %@", "Filter by child")).firstMatch
        let signOut = web.buttons.matching(NSPredicate(format: "label == %@", "Sign out")).firstMatch
        let draft = "Q2 offline draft sentinel"
        let navNames = ["Today", "Calendar", "Tasks", "Accounts", "Routines", "Daily tools", "Library", "History", "Devices", "Settings"]
        func stage(_ name: String) { print("Q2 parent UI: step " + phase + "." + name) }
        func diagnostic() -> String {
            // Fixed booleans only: no labels, entered text, URL or debugDescription.
            let bits = [web.exists, today.exists, today.exists && today.isHittable, routine.exists, routine.exists && routine.isHittable,
                        familyVisible(), childFilter.exists, newRoutine.exists,
                        field.exists, field.exists && AssociatedUIContract.emptyTextValue(field.value), save.exists, save.exists && save.isEnabled]
            return "phase=" + phase + ", bits=" + bits.map { $0 ? "1" : "0" }.joined()
        }
        func require(_ label: String, _ condition: () -> Bool) async throws {
            try await waitFor(label, diagnostic: diagnostic, condition)
        }
        func tapNav(_ name: String) async throws {
            let target = web.links.matching(NSPredicate(format: "label == %@", name)).firstMatch
            let index = try XCTUnwrap(navNames.firstIndex(of: name))
            // Phone layouts put the fifth link beyond the first row. Open
            // the real menu before relying on WebKit to expose clipped links.
            let more = web.buttons.matching(NSPredicate(format: "label == %@", "More"))
            if more.count == 1 && more.firstMatch.isHittable && more.firstMatch.isEnabled {
                more.firstMatch.tap()
            }
            try await require("Parent navigation exists") { web.exists && target.exists }
            for _ in 0..<4 {
                if target.isHittable && target.isEnabled { break }
                // The Today link can itself be off-screen after the editor.
                // Find an actual visible sibling in this navigation row and
                // swipe across the row instead of swiping an invisible link.
                let anchors = navNames.enumerated().filter { $0.offset != index }.sorted {
                    abs($0.offset - index) < abs($1.offset - index)
                }
                for (offset, label) in anchors {
                    let matches = web.links.matching(NSPredicate(format: "label == %@", label))
                    guard matches.count == 1 else { continue }
                    let anchor = matches.firstMatch
                    guard anchor.exists, anchor.isHittable,
                          let swipe = AssociatedUIContract.navigationSwipe(viewport: web.frame, anchor: anchor.frame, towardEarlier: index < offset) else { continue }
                    web.coordinate(withNormalizedOffset: CGVector(dx: swipe.start.x, dy: swipe.start.y))
                        .press(forDuration: 0.05, thenDragTo: web.coordinate(withNormalizedOffset: CGVector(dx: swipe.end.x, dy: swipe.end.y)))
                    break
                }
                try await Task.sleep(nanoseconds: 300_000_000)
            }
            try await require("Parent navigation hittable") { target.exists && target.isHittable && target.isEnabled }
            target.tap()
        }
        func openToday(offline: Bool) async throws {
            stage("dashboard")
            // Every launch loads the signed root document, whose initial tab
            // is Today. Wait for its actual content, not a partially rendered
            // navigation bar; do not tap while WebKit is restoring its tree.
            try await require("Parent WebView ready") { web.exists }
            stage("documentReady")
            try await require("Parent planning visible") {
                familyVisible() && (offline ? childFilter.exists : signOut.exists)
            }
            stage("planningVisible")
            // No restored editor is allowed. Check after the dashboard is
            // actually present; no navigation or dismiss action hides a draft.
            let editorAbsent = !field.exists && !save.exists && !cancel.exists
            if !editorAbsent { print("Q2 UI: diagnostic " + diagnostic()) }
            XCTAssertTrue(editorAbsent, "Administrative editor unexpectedly restored")
            stage("dashboardReady")
        }
        func openEditor() async throws {
            stage("routines")
            try await tapNav("Routines")
            stage("newRoutine")
            try await require("New routine control") { newRoutines.count == 1 && newRoutine.isHittable && newRoutine.isEnabled }
            newRoutine.tap()
            stage("editor")
            try await require("Actual routine editor") { fields.count == 1 && field.isEnabled && saves.count == 1 && cancels.count == 1 }
            stage("editorReady")
        }
        if leg == .prepare {
            try await openToday(offline: true)
            for title in ["Q2 routine", "Other private routine"] {
                let names = AssociatedUIContract.actionLabels(["Complete", "Cancel"], title: title).union([title])
                XCTAssertTrue(childControls(title, names).isEmpty, "Parent offline task actions must be absent")
            }
            try await openEditor()
            XCTAssertFalse(save.isEnabled, "Offline administrative Save must be disabled")
            XCTAssertTrue(AssociatedUIContract.emptyTextValue(field.value), "Routine name must be empty")
            // A WebKit modal can expose a real field but no AX hit point.
            // Use the visible portion of that unique field, not a guessed
            // screen coordinate. If offscreen, let XCTest scroll it first.
            stage("fieldLocate")
            try await waitFor("Routine name available", timeout: 10, diagnostic: diagnostic) {
                fields.count == 1 && field.exists && field.isEnabled
            }
            func tapName() {
                if let point = AssociatedUIContract.visibleFieldPoint(viewport: web.frame, field: field.frame) {
                    web.coordinate(withNormalizedOffset: CGVector(dx: point.x, dy: point.y)).tap()
                } else {
                    field.tap()
                }
            }
            stage("fieldTap")
            tapName()
            stage("fieldTapped")
            // Give WebKit time to present the keyboard before a single
            // bounded refocus; never repeat a text synthesis event.
            let focusDeadline = ProcessInfo.processInfo.systemUptime + 3
            while !app.keyboards.firstMatch.exists && ProcessInfo.processInfo.systemUptime < focusDeadline {
                try await Task.sleep(nanoseconds: 300_000_000)
            }
            if !app.keyboards.firstMatch.exists {
                try await waitFor("Routine name available", timeout: 10, diagnostic: diagnostic) {
                    fields.count == 1 && field.exists && field.isEnabled
                }
                tapName()
            }
            stage("keyboardWait")
            try await waitFor("Routine editor keyboard ready", timeout: 10, diagnostic: diagnostic) {
                fields.count == 1 && field.isEnabled && app.keyboards.firstMatch.exists
            }
            stage("keyboardReady")
            app.typeText(draft)
            stage("draftTyped")
            try await waitFor("Exact offline draft entered", timeout: 10, diagnostic: diagnostic) {
                fields.count == 1 && (field.value as? String) == draft && saves.count == 1 && !save.isEnabled
            }
            stage("draftVerified")
            print("Q2 parent UI: parent offline read-only")
            stage("terminate")
            stop(); try await checkpoint("parentPersist")
            return
        }
        if leg == .persist {
            try await openToday(offline: true)
            try await openEditor()
            stage("verifyDraft")
            XCTAssertTrue(AssociatedUIContract.emptyTextValue(field.value) && !save.isEnabled, "Offline draft must not persist")
            print("Q2 parent UI: parent draft absent after restart")
            stage("terminate")
            stop(); try await checkpoint("parentReconnect")
            return
        }
        let childTitle = "Other private routine"
        if leg == .reconnect {
            let logouts = web.buttons.matching(NSPredicate(format: "label == %@", "Sign out"))
            let logout = logouts.firstMatch
            let usernames = web.textFields.matching(NSPredicate(format: "label == %@", "Username"))
            let passwords = web.secureTextFields.matching(NSPredicate(format: "label == %@", "Password"))
            let pairOpens = web.buttons.matching(NSPredicate(format: "label == %@", "Pair a device"))
            let codes = web.textFields.matching(NSPredicate(format: "label == %@", "Pairing code"))
            let code = codes.firstMatch
            let pairActions = web.buttons.matching(NSPredicate(format: "label IN %@", pairLabels))
            let keyboard = app.keyboards.firstMatch
            func switchDiagnostic() -> String {
                let bits = [web.exists, field.exists, cancel.exists, logout.exists, logout.exists && logout.isHittable,
                            usernames.firstMatch.exists, passwords.firstMatch.exists, pairOpens.firstMatch.exists,
                            pairOpens.firstMatch.exists && pairOpens.firstMatch.isHittable, code.exists,
                            pair.exists, pair.exists && pair.isHittable, containsTitle(web, "Q2 routine"),
                            containsTitle(web, childTitle), keyboard.exists]
                return "phase=reconnect, switchBits=" + bits.map { $0 ? "1" : "0" }.joined()
            }
            // Use an actual unique, enabled control. WebKit can report no AX
            // hit point for visible content; never tap a guessed screen point
            // or a point covered by the software keyboard.
            func pointFor(_ target: XCUIElement) -> CGPoint? {
                let viewport = web.frame
                guard let point = AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: target.frame) else { return nil }
                let absolute = CGPoint(x: viewport.minX + viewport.width * point.x,
                                       y: viewport.minY + viewport.height * point.y)
                guard !keyboard.exists || !keyboard.frame.contains(absolute) else { return nil }
                return point
            }
            func tapControl(_ query: XCUIElementQuery, _ label: String, towardTop: Bool = false,
                            preferPoint: Bool = false) async throws {
                let target = query.firstMatch
                func available() -> Bool { query.count == 1 && target.exists && target.isEnabled }
                func tapIfVisible() -> Bool {
                    guard available() else { return false }
                    if !preferPoint && target.isHittable { target.tap(); return true }
                    if let point = pointFor(target) {
                        web.coordinate(withNormalizedOffset: CGVector(dx: point.x, dy: point.y)).tap()
                        return true
                    }
                    if target.isHittable { target.tap(); return true }
                    return false
                }
                try await waitFor(label, timeout: 15, diagnostic: switchDiagnostic) { available() }
                for attempt in 0...4 {
                    if tapIfVisible() { return }
                    if attempt < 4 {
                        if towardTop { web.swipeDown() } else { web.swipeUp() }
                        try await Task.sleep(nanoseconds: 300_000_000)
                    }
                }
                try await waitFor(label, timeout: 10, diagnostic: switchDiagnostic) {
                    available() && (target.isHittable || pointFor(target) != nil)
                }
                guard tapIfVisible() else { XCTFail(label); throw NSError(domain: "Q2UITest", code: 1) }
            }
            try await openToday(offline: false)
            try await openEditor()
            try await waitFor("Authenticated online Save", diagnostic: switchDiagnostic) { save.exists && save.isEnabled }
            stage("verifyDraft")
            XCTAssertTrue(AssociatedUIContract.emptyTextValue(field.value), "Offline draft must not replay")
            stage("cancelTap")
            try await tapControl(cancels, "Cancel the empty online editor")
            // If WebKit consumed the first touch to dismiss the keyboard, retry
            // only the same unique Cancel on the still-empty, open form.
            let closeDeadline = ProcessInfo.processInfo.systemUptime + 3
            while cancel.exists && ProcessInfo.processInfo.systemUptime < closeDeadline {
                try await Task.sleep(nanoseconds: 250_000_000)
            }
            if cancels.count == 1 && fields.count == 1 && saves.count == 1 &&
                AssociatedUIContract.emptyTextValue(field.value) && cancel.isEnabled && !keyboard.exists,
                let point = pointFor(cancel) {
                web.coordinate(withNormalizedOffset: CGVector(dx: point.x, dy: point.y)).tap()
            }
            stage("cancelTapped")
            try await waitFor("Online editor dismissed", timeout: 20, diagnostic: switchDiagnostic) {
                fields.count == 0 && saves.count == 0 && cancels.count == 0
            }
            stage("editorClosed")
            print("Q2 parent UI: parent reconnected editor")
            stage("logoutTap")
            try await tapControl(logouts, "Parent explicit logout", towardTop: true)
            stage("logoutTapped")
            try await waitFor("Logged out and private planning absent", diagnostic: switchDiagnostic) {
                usernames.count == 1 && passwords.count == 1 && pairOpens.count == 1 && !logout.exists &&
                    !containsTitle(web, "Q2 routine") && !containsTitle(web, childTitle)
            }
            stage("loginReady")
            try await tapControl(pairOpens, "Open child association form")
            stage("pairOpenTapped")
            try await waitFor("Child association input", timeout: 20, diagnostic: switchDiagnostic) {
                codes.count == 1 && code.isEnabled && !usernames.firstMatch.exists && !passwords.firstMatch.exists
            }
            stage("codeLocate")
            try await tapControl(codes, "Child association input", preferPoint: true)
            stage("codeTapped")
            let focusDeadline = ProcessInfo.processInfo.systemUptime + 3
            while !keyboard.exists && ProcessInfo.processInfo.systemUptime < focusDeadline {
                try await Task.sleep(nanoseconds: 300_000_000)
            }
            if !keyboard.exists { try await tapControl(codes, "Child association input", preferPoint: true) }
            stage("switchKeyboardWait")
            try await waitFor("Child association keyboard ready", timeout: 10, diagnostic: switchDiagnostic) {
                codes.count == 1 && code.isEnabled && keyboard.exists
            }
            stage("switchKeyboardReady")
            app.typeText(switchToken)
            stage("switchCodeTyped")
            try await waitFor("Exact switched invitation entered", timeout: 10, diagnostic: switchDiagnostic) {
                codes.count == 1 && (code.value as? String) == switchToken
            }
            stage("switchCodeVerified")
            try await tapControl(pairActions, "Child association action")
            stage("pairSubmitted")
            let open = AssociatedUIContract.actionLabels(["Complete"], title: childTitle)
            try await waitFor("Other child only", diagnostic: switchDiagnostic) {
                childControls(childTitle, open).count == 1 && !containsTitle(web, "Q2 routine")
            }
            stage("childReady")
            print("Q2 parent UI: parent switched child")
            try await checkpoint("parentSwitched")
            stop(); try await checkpoint("switchedOffline")
            return
        }
        try await waitFor("Other child's isolated offline task") {
            let controls = childControls(childTitle, [childTitle]).filter { checked($0) == false && $0.isEnabled }
            return controls.count == 1 && !containsTitle(web, "Q2 routine")
        }
        print("Q2 parent UI: switched child offline")
        stop(); try await checkpoint("parentFinished")
    }
}
