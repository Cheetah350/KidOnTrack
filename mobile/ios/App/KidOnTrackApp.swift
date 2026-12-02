import Foundation
import SwiftUI
import UserNotifications
import WebKit
import WidgetKit

@main
struct KidOnTrackApp: App {
    @UIApplicationDelegateAdaptor(ReminderAppDelegate.self) private var reminderDelegate

    var body: some Scene {
        WindowGroup { RootView() }
    }
}

struct RootView: View {
    @AppStorage("origin") private var origin = ""
    @AppStorage("localNotifications") private var localNotifications = false
    @AppStorage("erasing") private var erasing = false
    @State private var invitation = ""
    @State private var initial: URL?
    @State private var invalidInvitation = false
    @StateObject private var discovery = LanDiscovery()
    @State private var checking = false
    @State private var verificationFailure: NativeWebFailure?
    @State private var confirmReset = false
    @State private var failure: NativeWebFailure?
    @State private var retry = 0
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        VStack {
            if erasing {
                ProgressView("Erasing local data…")
            } else if origin.isEmpty {
                setupView
            } else {
                HStack {
                    Button(action: toggleReminders) {
                        if localNotifications {
                            Label("Disable local reminders", systemImage: "bell.slash")
                        } else {
                            Label("Enable local reminders", systemImage: "bell")
                        }
                    }
                    Spacer()
                    Button("Forget server", role: .destructive) { confirmReset = true }
                }
                if let failure {
                    VStack(alignment: .leading) {
                        Text(failureNotice(failure)).font(.callout)
                        Button("Connect") { retry += 1 }
                            .buttonStyle(.bordered)
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }
                if let url = initial ?? URL(string: origin + "/") {
                    SecureWeb(url: url, origin: origin, retry: retry, failure: $failure)
                }
            }
        }
        .padding(origin.isEmpty && !erasing ? 0 : 8)
        .confirmationDialog("Erase the local session and widget data? Server data stays intact.",
                            isPresented: $confirmReset, titleVisibility: .visible) {
            Button("Erase", role: .destructive) { reset() }
        }
        .onAppear {
            if erasing { reset() }
            else if !origin.isEmpty { refreshNativeSummary() }
        }
        .onChange(of: scenePhase) { phase in
            if phase != .active { discovery.cancel() }
            if phase == .active && !erasing && !origin.isEmpty {
                refreshNativeSummary()
                if failure == .connection || failure == .http { retry += 1 }
            }
        }
    }

    private func refreshNativeSummary() {
        let snapshot = Snapshot.load()
        if snapshot == nil { Snapshot.clear() }
        LocalReminders.schedule(snapshot)
        WidgetCenter.shared.reloadAllTimelines()
    }

    private func failureNotice(_ failure: NativeWebFailure) -> String {
        let language = Bundle.main.preferredLocalizations.first?.split(separator: "-").first.map(String.init)
        switch failure {
        case .tls:
            switch language {
            case "fr": return "Certificat HTTPS non vérifié. Demande à un parent de vérifier le nom du serveur et la confiance TLS."
            case "nl": return "HTTPS-certificaat niet geverifieerd. Vraag een ouder de servernaam en TLS-vertrouwen te controleren."
            case "de": return "HTTPS-Zertifikat nicht verifiziert. Bitte einen Elternteil, Servername und TLS-Vertrauen zu prüfen."
            default: return "HTTPS certificate not verified. Ask a parent to check the server name and TLS trust."
            }
        case .renderer:
            switch language {
            case "fr": return "L’interface s’est arrêtée. Réessaie sans effacer les données locales."
            case "nl": return "De interface is gestopt. Probeer opnieuw zonder lokale gegevens te wissen."
            case "de": return "Die Oberfläche wurde beendet. Versuche es erneut, ohne lokale Daten zu löschen."
            default: return "The interface stopped. Retry without clearing local data."
            }
        case .http, .connection: return connectionNotice
        }
    }

    private var connectionNotice: String {
        switch Bundle.main.preferredLocalizations.first?.split(separator: "-").first.map(String.init) {
        case "fr": return "Connexion indisponible. Réessaie avec ton serveur de confiance."
        case "nl": return "Verbinding niet beschikbaar. Probeer opnieuw met je vertrouwde server."
        case "de": return "Keine Verbindung. Versuche es erneut mit deinem vertrauenswürdigen Server."
        default: return "Connection unavailable. Retry with your trusted server."
        }
    }

    private var setupView: some View {
        let accent = Color(red: 0.09, green: 0.49, blue: 0.39)
        return ScrollView {
            VStack(spacing: 24) {
                VStack(spacing: 12) {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.system(size: 46, weight: .semibold))
                        .foregroundStyle(accent)
                        .padding(18)
                        .background(accent.opacity(0.13), in: RoundedRectangle(cornerRadius: 24))
                        .accessibilityHidden(true)
                    Text("KidOnTrack")
                        .font(.largeTitle.bold())
                        .multilineTextAlignment(.center)
                }
                VStack(alignment: .leading, spacing: 16) {
                    TextField("HTTPS address or invitation link", text: $invitation)
                        .autocorrectionDisabled()
                        .textInputAutocapitalization(.never)
                        .keyboardType(.URL)
                        .textContentType(.URL)
                        .textFieldStyle(.roundedBorder)
                        .submitLabel(.go)
                        .onSubmit(connect)
                        .privacySensitive()
                        .disabled(checking)
                    if invalidInvitation {
                        Text("Enter a valid HTTPS address or invitation link.")
                            .font(.callout)
                            .foregroundStyle(.red)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if let verificationFailure {
                        Text(failureNotice(verificationFailure)).font(.callout).foregroundStyle(.red)
                    }
                    if checking { ProgressView() }
                    Button(action: connect) {
                        Text("Connect")
                            .font(.headline)
                            .frame(maxWidth: .infinity, minHeight: 44)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(accent)
                    .disabled(checking || discovery.running)
                    Button(discovery.running ? discoveryText(1) : discoveryText(0)) {
                        if discovery.running { discovery.cancel() }
                        else { discovery.start() }
                    }.disabled(checking)
                    if discovery.completed && discovery.hints.isEmpty {
                        Text(discoveryText(2)).font(.callout)
                    }
                    if !discovery.hints.isEmpty {
                        Text(discoveryText(3)).font(.caption)
                        ForEach(discovery.hints, id: \.self) { hint in
                            Button(hint) {
                                invitation = hint
                                invalidInvitation = false
                                verificationFailure = nil
                                discovery.cancel()
                            }.disabled(checking)
                        }
                    }
                }
                .padding(20)
                .background(Color(uiColor: .secondarySystemGroupedBackground),
                            in: RoundedRectangle(cornerRadius: 20))
            }
            .frame(maxWidth: 460)
            .padding(.horizontal, 24)
            .padding(.vertical, 40)
            .frame(maxWidth: .infinity)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(uiColor: .systemGroupedBackground))
    }

    private func connect() {
        guard !checking, !discovery.running else { return }
        discovery.cancel()
        verificationFailure = nil
        guard let url = PrivateOrigin.invitation(invitation),
              let connection = PrivateOrigin.from(url) else {
            invalidInvitation = true
            return
        }
        invalidInvitation = false
        checking = true
        Task { @MainActor in
            let issue = await ServerProbe.verify(url)
            checking = false
            guard origin.isEmpty, !erasing else { return }
            if let issue {
                verificationFailure = issue
                return
            }
            initial = url
            failure = nil
            origin = connection
            invitation = ""
        }
    }

    private func discoveryText(_ index: Int) -> String {
        switch Bundle.main.preferredLocalizations.first?.split(separator: "-").first.map(String.init) {
        case "fr": return ["Rechercher un serveur local","Arrêter la recherche","Aucun serveur détecté. Utilise son adresse ou son lien d’invitation.","Adresses non vérifiées"][index]
        case "nl": return ["Lokale server zoeken","Zoeken stoppen","Geen server gevonden. Gebruik het adres of de uitnodigingslink.","Niet-geverifieerde adressen"][index]
        case "de": return ["Lokalen Server suchen","Suche stoppen","Kein Server gefunden. Verwende die Adresse oder den Einladungslink.","Nicht verifizierte Adressen"][index]
        default: return ["Find local server","Stop searching","No server found. Use its address or invitation link.","Unverified addresses"][index]
        }
    }

    private func toggleReminders() {
        if localNotifications {
            localNotifications = false
            LocalReminders.cancel()
            return
        }
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, _ in
            DispatchQueue.main.async {
                guard !erasing, !origin.isEmpty else { return }
                localNotifications = granted
                if granted { LocalReminders.schedule(Snapshot.load()) }
            }
        }
    }

    private func reset() {
        erasing = true
        failure = nil
        initial = nil
        localNotifications = false
        Snapshot.clear()
        WidgetCenter.shared.reloadAllTimelines()
        LocalReminders.cancel()
        WKWebsiteDataStore.default().removeData(ofTypes: WKWebsiteDataStore.allWebsiteDataTypes(),
                                                modifiedSince: .distantPast) {
            DispatchQueue.main.async {
                origin = ""
                erasing = false
            }
        }
    }
}

private final class ServerProbe: NSObject, URLSessionTaskDelegate {
    // Reject redirects. The default TLS challenge handler is not overridden.
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }

    // nil means a successful, bounded and normally TLS-validated probe.
    static func verify(_ invitation: URL) async -> NativeWebFailure? {
        guard let url = PrivateOrigin.health(invitation) else { return .connection }
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.httpCookieStorage = nil
        configuration.urlCredentialStorage = nil
        configuration.urlCache = nil
        configuration.timeoutIntervalForRequest = 5
        configuration.timeoutIntervalForResource = 10
        configuration.waitsForConnectivity = false
        let session = URLSession(configuration: configuration, delegate: ServerProbe(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        do {
            var request = URLRequest(url: url)
            request.setValue("application/json", forHTTPHeaderField: "Accept")
            let (bytes, response) = try await session.bytes(for: request)
            guard let http = response as? HTTPURLResponse else { return .connection }
            guard http.statusCode == 200 else { return NativeWebFailure.httpStatus(http.statusCode) ?? .connection }
            var data = Data()
            for try await byte in bytes {
                guard data.count < 4096 else { return .connection }
                data.append(byte)
            }
            guard let value = try JSONSerialization.jsonObject(with: data) as? [String:Any],
                  value["application"] as? String == "KidOnTrack", value["status"] as? String == "ok" else { return .connection }
            return nil
        } catch { return NativeWebFailure.classify(error) ?? .connection }
    }
}

struct SecureWeb: UIViewRepresentable {
    let url: URL
    let origin: String
    let retry: Int
    @Binding var failure: NativeWebFailure?

    func makeCoordinator() -> Coordinator { Coordinator(origin: origin, retry: retry, failure: $failure) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.userContentController.add(context.coordinator, name: "kot")
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        context.coordinator.activeNavigation = view.load(URLRequest(url: url))
        return view
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {
        context.coordinator.failure = $failure
        if context.coordinator.lastRetry != retry {
            context.coordinator.lastRetry = retry
            guard let root = URL(string: origin + "/") else { return }
            // Never replay an invitation or bypass normal HTTPS validation.
            context.coordinator.activeNavigation = uiView.load(URLRequest(url: root))
        }
    }

    static func dismantleUIView(_ uiView: WKWebView, coordinator: Coordinator) {
        coordinator.detach()
        uiView.navigationDelegate = nil
        uiView.configuration.userContentController.removeScriptMessageHandler(forName: "kot")
        uiView.stopLoading()
    }

    final class Coordinator: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
        private let origin: String
        var lastRetry: Int
        var failure: Binding<NativeWebFailure?>
        var activeNavigation: WKNavigation?
        private var detached = false

        private var active: Bool {
            !detached && !UserDefaults.standard.bool(forKey: "erasing")
                && UserDefaults.standard.string(forKey: "origin") == origin
        }

        func detach() {
            detached = true
            activeNavigation = nil
        }

        init(origin: String, retry: Int, failure: Binding<NativeWebFailure?>) {
            self.origin = origin
            self.lastRetry = retry
            self.failure = failure
        }

        func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
            if active { activeNavigation = navigation }
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            if active, let navigation, navigation === activeNavigation { failure.wrappedValue = nil }
        }

        private func failedNavigation(_ navigation: WKNavigation?, _ error: Error) {
            guard active, let navigation, navigation === activeNavigation,
                  let issue = NativeWebFailure.classify(error) else { return }
            failure.wrappedValue = issue
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            failedNavigation(navigation, error)
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            failedNavigation(navigation, error)
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            guard active else { return }
            activeNavigation = nil
            failure.wrappedValue = .renderer
        }

        func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                     decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
            guard active else { decisionHandler(.cancel); return }
            if response.isForMainFrame, let http = response.response as? HTTPURLResponse,
               let issue = NativeWebFailure.httpStatus(http.statusCode) {
                failure.wrappedValue = issue
                decisionHandler(.cancel)
            } else {
                decisionHandler(.allow)
            }
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard active, let url = action.request.url, PrivateOrigin.from(url) == origin,
                  action.targetFrame?.isMainFrame == true else {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.allow)
        }

        func userContentController(_ controller: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            guard active, message.frameInfo.isMainFrame,
                  let url = message.frameInfo.request.url, PrivateOrigin.from(url) == origin,
                  let body = message.body as? [String: Any], let type = body["type"] as? String else {
                return
            }
            if type == "clear" {
                Snapshot.clear()
                WidgetCenter.shared.reloadAllTimelines()
                LocalReminders.cancel()
                return
            }

            let now = Date().timeIntervalSince1970
            guard type == "snapshot", let done = body["done"] as? Int,
                  let total = body["total"] as? Int, let milliseconds = body["next"] as? Double else {
                return
            }
            guard let until = body["valid_until"] as? Double else {
                Snapshot.clear()
                WidgetCenter.shared.reloadAllTimelines()
                LocalReminders.cancel()
                return
            }
            let snapshot = Snapshot(done: done, total: total, next: milliseconds / 1000,
                                    saved: now, validUntil: until / 1000, language: body["language"] as? String)
            guard snapshot.isFresh(at: now) else {
                Snapshot.clear()
                WidgetCenter.shared.reloadAllTimelines()
                LocalReminders.cancel()
                return
            }
            snapshot.save()
            WidgetCenter.shared.reloadAllTimelines()
            LocalReminders.schedule(snapshot)
        }
    }
}
