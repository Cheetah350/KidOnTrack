import SwiftUI
import UserNotifications
import WebKit
import WidgetKit

@main
struct KidOnTrackApp: App {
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
    @State private var confirmReset = false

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
                if let url = initial ?? URL(string: origin + "/") {
                    SecureWeb(url: url, origin: origin)
                }
            }
        }
        .padding(origin.isEmpty && !erasing ? 0 : 8)
        .confirmationDialog("Erase the local session and widget data? Server data stays intact.",
                            isPresented: $confirmReset, titleVisibility: .visible) {
            Button("Erase", role: .destructive) { reset() }
        }
        .onAppear { if erasing { reset() } }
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
                    if invalidInvitation {
                        Text("Enter a valid HTTPS address or invitation link.")
                            .font(.callout)
                            .foregroundStyle(.red)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Button(action: connect) {
                        Text("Connect")
                            .font(.headline)
                            .frame(maxWidth: .infinity, minHeight: 44)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(accent)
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
        guard let url = PrivateOrigin.invitation(invitation),
              let connection = PrivateOrigin.from(url) else {
            invalidInvitation = true
            return
        }
        initial = url
        origin = connection
        invitation = ""
        invalidInvitation = false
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

struct SecureWeb: UIViewRepresentable {
    let url: URL
    let origin: String

    func makeCoordinator() -> Coordinator { Coordinator(origin: origin) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.userContentController.add(context.coordinator, name: "kot")
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.load(URLRequest(url: url))
        return view
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}

    static func dismantleUIView(_ uiView: WKWebView, coordinator: Coordinator) {
        uiView.configuration.userContentController.removeScriptMessageHandler(forName: "kot")
        uiView.stopLoading()
    }

    final class Coordinator: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
        private let origin: String

        init(origin: String) { self.origin = origin }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url, PrivateOrigin.from(url) == origin,
                  action.targetFrame?.isMainFrame == true else {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.allow)
        }

        func userContentController(_ controller: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            guard !UserDefaults.standard.bool(forKey: "erasing"), message.frameInfo.isMainFrame,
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
            let snapshot = Snapshot(done: done, total: total, next: milliseconds / 1000,
                                    saved: now, language: body["language"] as? String)
            guard snapshot.isFresh(at: now) else { return }
            snapshot.save()
            WidgetCenter.shared.reloadAllTimelines()
            LocalReminders.schedule(snapshot)
        }
    }
}
