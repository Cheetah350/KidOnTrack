import Foundation
import SwiftUI
import UIKit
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
    @State private var scanner: FamilyScanner.Mode?
    @State private var invalidInvitation = false
    @StateObject private var discovery = LanDiscovery()
    @State private var checking = false
    @State private var verificationFailure: NativeWebFailure?
    @State private var confirmReset = false
    @State private var failure: NativeWebFailure?
    @State private var retry = 0
    @State private var runtimeReady = false
    @State private var runtimePreparing = false
    @State private var runtimeFailure: NativeWebFailure?
    @State private var recoveryNeeded = false
    @State private var recoveryUsername = ""
    @State private var recoveryPassword = ""
    @State private var recoveryInvitation = ""
    @State private var signedShell: VerifiedShellStore.LoadedShell?
    @State private var signedProfile: String?
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        VStack {
            if !runtimeReady {
                if let runtimeFailure {
                    Text(failureNotice(runtimeFailure)).padding()
                    Button("Connect") { prepareRuntime() }.buttonStyle(.bordered).disabled(runtimePreparing)
                    if recoveryNeeded { ScrollView { recoveryView } }
                } else { ProgressView("KidOnTrack") }
            } else if erasing {
                ProgressView("Erasing local data…")
                if let failure {
                    Text(failureNotice(failure))
                    Button("Connect") { reset() }.buttonStyle(.bordered)
                }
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
                            .accessibilityIdentifier("kot-web-\(failure)")
                        Button("Connect") { retry += 1 }
                            .buttonStyle(.bordered)
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }
                if let url = (retry == 0 ? initial : nil) ?? URL(string: origin + "/") {
                    SecureWeb(url: url, origin: origin, retry: retry, shell: signedShell, profile: signedProfile,
                              failure: $failure, consumeInvitation: {
                                  // Keep the pairing fragment only until WebKit has accepted the initial request.
                                  if initial == url { initial = nil }
                              })
                        .id(signedShell == nil ? 0 : retry)
                }
            }
        }
        .padding(origin.isEmpty && !erasing ? 0 : 8)
        .confirmationDialog("Erase the local session and widget data? Server data stays intact.",
                            isPresented: $confirmReset, titleVisibility: .visible) {
            Button("Erase", role: .destructive) { reset() }
        }
        .sheet(item: $scanner) { mode in
            FamilyScanner(mode: mode) { url, pin in
                guard signedShell != nil, signedProfile != nil else { return }
                verify(url, pin: pin)
            }
        }
        .onAppear { prepareRuntime() }
        .onChange(of: scenePhase) { phase in
            if phase != .active { discovery.cancel() }
            if phase == .active && runtimeReady && !erasing && !origin.isEmpty {
                refreshNativeSummary()
                if failure == .connection || failure == .http { retry += 1 }
            }
        }
    }

    private var recoveryView: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(recoveryText(0)).font(.callout)
            TextField(recoveryText(1), text: $recoveryInvitation)
                .textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder).privacySensitive()
            Button(recoveryText(2)) {
                let code = recoveryInvitation.trimmingCharacters(in: .whitespacesAndNewlines)
                recoveryInvitation = ""
                prepareRuntime(recovery: .invitation(code))
            }.disabled(runtimePreparing || recoveryInvitation.isEmpty)
            TextField(recoveryText(3), text: $recoveryUsername)
                .textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder).privacySensitive()
            SecureField(recoveryText(4), text: $recoveryPassword).textFieldStyle(.roundedBorder).privacySensitive()
            Button(recoveryText(5)) {
                let recovery = NativeProfileMigration.Recovery.parent(username: recoveryUsername, password: recoveryPassword)
                recoveryUsername = ""; recoveryPassword = ""
                prepareRuntime(recovery: recovery)
            }.disabled(runtimePreparing || recoveryUsername.isEmpty || recoveryPassword.isEmpty)
        }.padding()
    }

    private func recoveryText(_ index: Int) -> String {
        switch Bundle.main.preferredLocalizations.first?.split(separator: "-").first.map(String.init) {
        case "fr": return ["Reconnecte le même compte. Les anciennes modifications resteront à vérifier, sans envoi automatique.","Nouveau code d’association","Réassocier le compte","Identifiant parent","Mot de passe parent","Reconnecter le parent"][index]
        case "nl": return ["Verbind hetzelfde account opnieuw. Oude wijzigingen blijven ter controle bewaard en worden niet automatisch verzonden.","Nieuwe koppelcode","Account opnieuw koppelen","Gebruikersnaam ouder","Wachtwoord ouder","Ouder opnieuw verbinden"][index]
        case "de": return ["Verbinde dasselbe Konto erneut. Alte Änderungen bleiben zur Prüfung erhalten und werden nicht automatisch gesendet.","Neuer Kopplungscode","Konto erneut koppeln","Benutzername Elternteil","Passwort Elternteil","Elternkonto erneut verbinden"][index]
        default: return ["Reconnect the same account. Old changes remain for review and will not be sent automatically.","New pairing code","Pair account again","Parent username","Parent password","Reconnect parent"][index]
        }
    }

    private func prepareRuntime(recovery: NativeProfileMigration.Recovery? = nil) {
        guard !runtimeReady, !runtimePreparing else { return }
        runtimePreparing = true
        runtimeFailure = nil
        Task { @MainActor in
            defer { runtimePreparing = false }
            do {
                let pins = try NativeShellAuthorization.read()
                // Verify the exact bundled generation before touching either profile.
                if let pins {
                    signedShell = try await Task.detached(priority: .userInitiated) { try NativeShellRuntime.load(pins) }.value
                }
                do { signedProfile = try await NativeShellRuntime.prepareProfile(signed: pins != nil, origin: origin, erasing: erasing, recovery: recovery) }
                catch NativeProfileMigration.Failure.noSession {
                    recoveryNeeded = true
                    // A known-invalid legacy session must not keep derived widget data visible.
                    Snapshot.clear(); LocalReminders.cancel(); WidgetCenter.shared.reloadAllTimelines()
                    runtimeFailure = .profile; return
                }
                catch { runtimeFailure = .profile; return }
                recoveryNeeded = false
                recoveryUsername = ""; recoveryPassword = ""; recoveryInvitation = ""
                runtimeReady = true
                if erasing { reset() }
                else if !origin.isEmpty { refreshNativeSummary() }
            } catch { runtimeFailure = .nativeShell }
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
        case .nativeShell, .profile:
            let profile = failure == .profile
            switch language {
            case "fr": return profile ? "Profil existant conservé. Migration du profil requise." : "Interface signée indisponible. Réessaie sans effacer les données."
            case "nl": return profile ? "Bestaand profiel behouden. Profilmigratie vereist." : "Ondertekende interface niet beschikbaar. Probeer opnieuw zonder gegevens te wissen."
            case "de": return profile ? "Vorhandenes Profil bleibt erhalten. Profilmigration erforderlich." : "Signierte Oberfläche nicht verfügbar. Erneut versuchen, ohne Daten zu löschen."
            default: return profile ? "Existing profile retained. Profile migration required." : "Signed interface unavailable. Retry without clearing data."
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
                    if signedShell != nil && signedProfile != nil {
                        Button { scanner = .camera } label: {
                            Label("Scan QR code", systemImage: "qrcode.viewfinder")
                                .font(.headline).frame(maxWidth: .infinity, minHeight: 44)
                        }
                        .buttonStyle(.borderedProminent).tint(accent)
                        .accessibilityIdentifier("kot-qr-scan")
                        .disabled(checking || discovery.running)
                        Button { scanner = .manual } label: {
                            Label("QR text", systemImage: "keyboard").frame(minHeight: 44)
                        }.accessibilityIdentifier("kot-qr-manual").disabled(checking || discovery.running)
                        Divider()
                    }
                    TextField("HTTPS address or invitation link", text: $invitation)
                        .accessibilityIdentifier("kot-setup-address")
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
                            .accessibilityIdentifier("kot-setup-invalid")
                            .font(.callout)
                            .foregroundStyle(.red)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if let verificationFailure {
                        Text(failureNotice(verificationFailure)).font(.callout).foregroundStyle(.red)
                            .accessibilityIdentifier("kot-setup-\(verificationFailure)")
                    }
                    if checking { ProgressView() }
                    Button(action: connect) {
                        Text("Connect")
                            .font(.headline)
                            .frame(maxWidth: .infinity, minHeight: 44)
                    }
                    .accessibilityIdentifier("kot-setup-connect")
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
        guard let url = PrivateOrigin.invitation(invitation) else {
            invalidInvitation = true
            return
        }
        verify(url, pin: nil)
    }

    private func verify(_ url: URL, pin: FamilyTLS?) {
        guard !checking, !discovery.running, !erasing, origin.isEmpty,
              let connection = PrivateOrigin.from(url), pin == nil || pin?.origin == connection else { return }
        verificationFailure = nil
        invalidInvitation = false
        checking = true
        Task { @MainActor in
            let issue = await ServerProbe.verify(url, pin: pin)
            checking = false
            guard origin.isEmpty, !erasing else { return }
            if let issue {
                verificationFailure = issue
                return
            }
            do {
                if let pin { try FamilyTrustStore.save(pin) }
                else if signedProfile != nil { try FamilyTrustStore.erase() }
            } catch { verificationFailure = .tls; return }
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
        retry = 0
        localNotifications = false
        Snapshot.clear()
        WidgetCenter.shared.reloadAllTimelines()
        LocalReminders.cancel()
        if let signedProfile, !origin.isEmpty {
            do {
                try NativeShellWeb.erase(profile: signedProfile, origin: origin)
                try FamilyTrustStore.erase()
            }
            catch { failure = .nativeShell; return }
        }
        WKWebsiteDataStore.default().removeData(ofTypes: WKWebsiteDataStore.allWebsiteDataTypes(),
                                                modifiedSince: .distantPast) {
            DispatchQueue.main.async {
                origin = ""
                erasing = false
            }
        }
    }
}

private enum ServerProbe {
    static func verify(_ invitation: URL, pin: FamilyTLS?) async -> NativeWebFailure? {
        guard let url = PrivateOrigin.health(invitation), pin == nil || pin?.origin == PrivateOrigin.from(url) else { return .connection }
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.httpCookieStorage = nil
        configuration.urlCredentialStorage = nil
        configuration.urlCache = nil
        configuration.timeoutIntervalForRequest = 5
        configuration.timeoutIntervalForResource = 10
        configuration.waitsForConnectivity = false
        let session = URLSession(configuration: configuration, delegate: FamilyTransport(pin: pin), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        do {
            var request = URLRequest(url: url)
            request.setValue("application/json", forHTTPHeaderField: "Accept")
            let (bytes, response) = try await session.bytes(for: request)
            guard let http = response as? HTTPURLResponse, http.url == url else { return .connection }
            guard http.statusCode == 200 else { return NativeWebFailure.httpStatus(http.statusCode) ?? .connection }
            var data = Data()
            for try await byte in bytes {
                guard data.count < 4096 else { return .connection }
                data.append(byte)
            }
            guard let value = try JSONSerialization.jsonObject(with: data) as? [String:Any],
                  value["application"] as? String == "KidOnTrack", value["status"] as? String == "ok" else { return .connection }
            return nil
        } catch { return NativeWebFailure.classify(error) ?? (pin == nil ? .connection : .tls) }
    }
}

struct SecureWeb: UIViewRepresentable {
    let url: URL
    let origin: String
    let retry: Int
    let shell: VerifiedShellStore.LoadedShell?
    let profile: String?
    @Binding var failure: NativeWebFailure?
    let consumeInvitation: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator(origin: origin, retry: retry, nativeMode: shell != nil, failure: $failure) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.userContentController.add(context.coordinator, name: "kot")
        var target = url
        if let shell {
            do {
                guard let profile, let local = NativeShellRuntime.localURL(origin: origin, invitation: url) else { throw NativeShellPolicy.Rejected.session }
                let native = try NativeShellWeb(shell: shell, profile: profile, origin: origin)
                context.coordinator.nativeTransport = native
                configuration.setURLSchemeHandler(native, forURLScheme: NativeShellPolicy.scheme)
                configuration.userContentController.addScriptMessageHandler(native, contentWorld: .page, name: "kotTransport")
                configuration.userContentController.addUserScript(WKUserScript(
                    source: "Object.defineProperties(window,{__kotNativeVerifiedShell:{value:true},__kotIOSNativeTransport:{value:true}});",
                    injectionTime: .atDocumentStart, forMainFrameOnly: true))
                #if DEBUG && targetEnvironment(simulator)
                configuration.userContentController.addUserScript(WKUserScript(
                    source: #"""
                    (()=>{const state={error:false,rejection:false,csp:false};
                    Object.defineProperty(window,'__kotStartupDiagnostic',{value:state});
                    window.addEventListener('error',()=>{state.error=true},true);
                    window.addEventListener('unhandledrejection',()=>{state.rejection=true});
                    window.addEventListener('securitypolicyviolation',()=>{state.csp=true});})();
                    """#,
                    injectionTime: .atDocumentStart, forMainFrameOnly: true))
                #endif
                target = local
            } catch {
                NativeShellStartupTrace.record("transport-init-failed")
                DispatchQueue.main.async { failure = .nativeShell }
                return WKWebView(frame: .zero, configuration: configuration)
            }
        }
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        context.coordinator.activeNavigation = view.load(URLRequest(url: target))
        if target.fragment != nil { DispatchQueue.main.async(execute: consumeInvitation) }
        return view
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {
        context.coordinator.failure = $failure
        if context.coordinator.lastRetry != retry {
            context.coordinator.lastRetry = retry
            guard let root = shell == nil ? URL(string: origin + "/") : NativeShellRuntime.localURL(origin: origin) else { return }
            // Never replay an invitation or bypass normal HTTPS validation.
            context.coordinator.activeNavigation = uiView.load(URLRequest(url: root))
        }
    }

    static func dismantleUIView(_ uiView: WKWebView, coordinator: Coordinator) {
        coordinator.detach()
        uiView.navigationDelegate = nil
        uiView.configuration.userContentController.removeScriptMessageHandler(forName: "kot")
        uiView.configuration.userContentController.removeScriptMessageHandler(forName: "kotTransport", contentWorld: .page)
        uiView.stopLoading()
    }

    @MainActor final class Coordinator: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
        private let origin: String
        private let nativeMode: Bool
        var nativeTransport: NativeShellWeb?
        var lastRetry: Int
        var failure: Binding<NativeWebFailure?>
        var activeNavigation: WKNavigation?
        private var detached = false
        private var summaryDocumentCommitted = false

        private var active: Bool {
            !detached && !UserDefaults.standard.bool(forKey: "erasing")
                && UserDefaults.standard.string(forKey: "origin") == origin
        }

        func detach() {
            detached = true
            summaryDocumentCommitted = false
            activeNavigation = nil
            nativeTransport?.detach()
            nativeTransport = nil
        }

        init(origin: String, retry: Int, nativeMode: Bool, failure: Binding<NativeWebFailure?>) {
            self.origin = origin
            self.nativeMode = nativeMode
            self.lastRetry = retry
            self.failure = failure
        }

        private func allows(_ url: URL) -> Bool {
            nativeMode ? NativeShellPolicy.document(url, host: NativeShellRuntime.host(origin)) : PrivateOrigin.from(url) == origin
        }

        func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
            if active { summaryDocumentCommitted = false; activeNavigation = navigation; nativeTransport?.navigationStarted() }
            #if DEBUG && targetEnvironment(simulator)
            if nativeMode, active, let navigation {
                for delay in [2.0, 8.0, 18.0, 60.0] {
                    DispatchQueue.main.asyncAfter(deadline: .now()+delay) { [weak self, weak webView] in
                        guard let self, let webView, self.active, navigation === self.activeNavigation else { return }
                        self.traceDocument(webView)
                    }
                }
            }
            #endif
        }

        func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
            if active, let navigation, navigation === activeNavigation { summaryDocumentCommitted = true; nativeTransport?.navigationCommitted() }
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            if active, let navigation, navigation === activeNavigation {
                failure.wrappedValue = nil
                if nativeMode { NativeShellStartupTrace.record("navigation-finished") }
            }
        }

        #if DEBUG && targetEnvironment(simulator)
        private func traceDocument(_ view: WKWebView) {
            // Return only booleans. Never export DOM text, URL, storage values
            // or JS exception messages (which can include invitation codes).
            view.evaluateJavaScript(#"""
            (()=>{const s=window.__kotStartupDiagnostic||{};return [
                !!document.querySelector('#main'),window.__kotIOSNativeTransport===true,
                typeof KotNativeTransport!=='undefined',typeof OfflineWindow!=='undefined',
                typeof me!=='undefined',!!document.querySelector('#pair-form'),
                !!document.querySelector('#login'),s.error===true,s.rejection===true,s.csp===true
            ].map(Number).join('')})()
            """#) { value, _ in
                guard let bits = value as? String, bits.range(of: #"\A[01]{10}\z"#, options: .regularExpression) != nil else {
                    NativeShellStartupTrace.record("document-probe-unavailable"); return
                }
                NativeShellStartupTrace.record("document-probe " + bits)
            }
            view.evaluateJavaScript(#"""
            (()=>{const q=s=>!!document.querySelector(s),known=typeof me!=='undefined';return [
                known&&me?.role==='child',known&&me===null,typeof offlineMode!=='undefined'&&offlineMode===true,
                q('#main [data-action="toggle"][aria-pressed="false"]'),q('#main [data-action="toggle"][aria-pressed="true"]'),
                q('#main [data-off-window]'),q('#main [data-off-window]:checked'),q('#main #off-reconnect'),
                q('#main #login'),q('#main .error:not(:empty)')
            ].map(Number).join('')})()
            """#) { value, _ in
                guard let bits = value as? String, bits.range(of: #"\A[01]{10}\z"#, options: .regularExpression) != nil else {
                    NativeShellStartupTrace.record("document-probe-unavailable"); return
                }
                NativeShellStartupTrace.record("dashboard-probe " + bits)
            }
            // Classify authentication errors using only fixed booleans. Never
            // return error text, token, storage marker, cookie or account ID.
            view.evaluateJavaScript(#"""
            (()=>{const q=s=>document.querySelector(s),form=q('#pair-form')||q('#login'),
                error=(q('#pair-error')||q('#login-error'))?.textContent?.trim()||'';
                let readable=false,revoked=false;
                try{const marker=localStorage.getItem('kot-offline-generation');readable=true;
                    revoked=typeof marker==='string'&&marker.startsWith('revoked:');}catch{}
                return [!!q('#pair-form'),!!q('#login'),
                    typeof authenticating!=='undefined'&&authenticating===true,
                    form?.querySelector('button')?.disabled===true,!!error,
                    !!error&&typeof tr==='function'&&error===tr('Session expirée'),
                    !!error&&typeof tr==='function'&&error===tr('Connexion au serveur indisponible. Réessaie lorsque le réseau revient.'),
                    !!error&&typeof F==='function'&&error===F('offline_storage_error'),
                    readable,revoked].map(v=>Number(!!v)).join('')})()
            """#) { value, _ in
                guard let bits = value as? String, bits.range(of: #"\A[01]{10}\z"#, options: .regularExpression) != nil else {
                    NativeShellStartupTrace.record("auth-probe-unavailable"); return
                }
                NativeShellStartupTrace.record("auth-probe " + bits)
            }
            // Inspect the actual parent document separately from XCTest's AX
            // tree. No text, field content, identifiers or storage values leave
            // the disposable simulator, and no state is modified.
            view.evaluateJavaScript(#"""
            (()=>{const q=s=>document.querySelector(s),known=typeof me!=='undefined',
                saved=typeof OfflineWindow!=='undefined'?OfflineWindow.get():null,
                editor=q('#modal #editor'),field=q('#modal #f-name'),save=editor?.querySelector('[type=submit]');return [
                known&&me?.role==='parent',typeof offlineMode!=='undefined'&&offlineMode===true,
                saved?.user?.role==='parent',!!saved&&typeof OfflineWindow!=='undefined'&&OfflineWindow.fresh(saved.window),
                !!q('#nav a[aria-current="page"][href="#today"]'),!!q('#main #parent-off-child'),
                !!q('#main #parent-off-day'),q('#modal')?.open===true,!!editor,!!field,
                !!field&&field.value.length===0,!!save&&save.disabled===true,
                !!q('#main #login'),!!q('#header')&&!q('#header').hidden
            ].map(v=>Number(!!v)).join('')})()
            """#) { value, _ in
                guard let bits = value as? String, bits.range(of: #"\A[01]{14}\z"#, options: .regularExpression) != nil else {
                    NativeShellStartupTrace.record("parent-probe-unavailable"); return
                }
                NativeShellStartupTrace.record("parent-probe " + bits)
            }
        }
        #endif

        private func failedNavigation(_ navigation: WKNavigation?, _ error: Error) {
            guard active, let navigation, navigation === activeNavigation,
                  let issue = NativeWebFailure.classify(error) else { return }
            summaryDocumentCommitted = false
            if nativeMode { NativeShellStartupTrace.record("navigation-failed") }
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
            summaryDocumentCommitted = false
            nativeTransport?.navigationStarted()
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
            if active, nativeMode, action.navigationType == .linkActivated, action.sourceFrame.isMainFrame,
               action.targetFrame?.isMainFrame == true, action.request.httpMethod == "GET",
               let url = action.request.url, NativeOAuthRoute.allows(origin: origin, url: url) {
                decisionHandler(.cancel)
                UIApplication.shared.open(url)
                return
            }
            guard active, let url = action.request.url, allows(url),
                  action.targetFrame?.isMainFrame == true else {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.allow)
        }

        func userContentController(_ controller: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            guard active, summaryDocumentCommitted, message.frameInfo.isMainFrame,
                  let url = message.frameInfo.request.url, allows(url),
                  let body = message.body as? [String: Any], let type = body["type"] as? String else {
                return
            }
            if type == "clear", Set(body.keys) == ["type"] {
                Snapshot.clear()
                WidgetCenter.shared.reloadAllTimelines()
                LocalReminders.cancel()
                return
            }

            let now = Date().timeIntervalSince1970
            guard type == "snapshot" else { return }
            guard let snapshot = NativeBridgeValues.snapshot(body, now: now) else {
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
