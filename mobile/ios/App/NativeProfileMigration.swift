import Foundation
import WebKit

/// Copy the known offline contract between origins using inert native documents.
/// No server HTML, web bridge, session credential or data erasure is involved.
@MainActor enum NativeProfileMigration {
    enum Failure: Error { case unavailable, invalid, timeout, noSession }
    enum Recovery {
        case parent(username: String, password: String)
        case invitation(String)
    }
    static let storageScript = #"""
// Executed in a native-owned inert document, never in the family web UI.
// Arguments and results are data, not interpolated executable JavaScript.
const KEYS=['kot-offline-generation','kot-offline-change','kot-offline-v2','kidontrack-language','myroutine-theme'];
const DB='kot-offline-window-v1', MAX=8*1024*1024;
function fail(){throw Error('Profile migration refused')}
function validate(raw){
    if(typeof raw!=='string'||new TextEncoder().encode(raw).length>MAX)fail();
    const value=JSON.parse(raw);
    if(!value||Object.keys(value).sort().join(',')!=='local,state'||!value.local||typeof value.local!=='object'||Array.isArray(value.local))fail();
    for(const [key,text] of Object.entries(value.local))if(!KEYS.includes(key)||typeof text!=='string')fail();
    let account=null;
    function user(u){
        if(!u||!Number.isSafeInteger(u.id)||u.id<1||!['child','parent'].includes(u.role)||u.scoped)fail();
        if(account&&(account.id!==u.id||account.role!==u.role))fail();
        account={id:u.id,role:u.role};
    }
    function operations(items,limit){
        if(!Array.isArray(items)||items.length>limit||items.some(x=>!x||typeof x.id!=='string'||!x.id||x.id.length>128))fail();
        if(new Set(items.map(x=>x.id)).size!==items.length)fail();
    }
    function pending(queue,conflicts){
        // A previously admitted source can contain 20k queued and 20k
        // conflicting intentions. Recovery must admit their exact union,
        // without enlarging the replay queue or the serialized byte limit.
        operations(queue,20000);operations(conflicts,40000);
        if(queue.length+conflicts.length>40000)fail();
        const ids=new Set(queue.map(x=>x.id));
        if(conflicts.some(x=>ids.has(x.id)))fail();
    }
    if(value.state!==null){
        const s=value.state,marker=value.local['kot-offline-generation'];
        const lock=typeof marker==='string'&&/^revoked:([a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}):([A-Za-z0-9_-]{1,128})$/.exec(marker);
        const matching=!!s&&typeof marker==='string'&&(marker.startsWith('revoked:')?lock&&lock[1]!==lock[2]&&[lock[1],lock[2]].includes(s.generation):s.generation===marker);
        if(!s||s.window?.protocol!==1||typeof s.generation!=='string'||!s.generation||!matching||!Number.isSafeInteger(s.local_revision)||s.local_revision<0)fail();
        if(lock&&s.generation===lock[1]&&(s.queue?.length||s.window.expires_at!=='1970-01-01T00:00:00Z'||!Array.isArray(s.window.tasks)||s.window.tasks.length||!Array.isArray(s.window.events)||s.window.events.length))fail();
        user(s.user);if(s.window.user_id!==s.user.id)fail();
        pending(s.queue,s.conflicts);
        if(s.user.role==='parent'&&s.queue.length)fail();
        if(s.user.role==='child'&&s.paired!==true)fail();
    }
    if(Object.hasOwn(value.local,'kot-offline-v2')){
        const old=JSON.parse(value.local['kot-offline-v2']);user(old.user);
        if(old.user.role!=='child'||!Array.isArray(old.items)||!Array.isArray(old.agenda)||!Array.isArray(old.material))fail();
        pending(old.queue,Object.hasOwn(old,'legacy_conflicts')?old.legacy_conflicts:[]);
    }
    return {value,account};
}
function openState(create){
    return new Promise((resolve,reject)=>{
        const req=indexedDB.open(DB,1);let absent=false;
        req.onupgradeneeded=()=>{if(create)req.result.createObjectStore('state');else{absent=true;req.transaction.abort()}};
        req.onsuccess=()=>{if(req.result.objectStoreNames.length!==1||!req.result.objectStoreNames.contains('state')){req.result.close();reject(Error('Unknown storage'));return}resolve(req.result)};
        req.onerror=()=>absent?resolve(null):reject(req.error);req.onblocked=()=>reject(Error('Storage blocked'));
    });
}
async function readState(){
    const db=await openState(false);if(!db)return null;
    try{return await new Promise((resolve,reject)=>{
        const tx=db.transaction('state','readonly'),store=tx.objectStore('state'),count=store.count(),req=store.get('current');
        tx.oncomplete=()=>{if(count.result===0&&req.result===undefined)resolve(null);else if(count.result===1&&req.result&&typeof req.result==='object'&&!Array.isArray(req.result))resolve(req.result);else reject(Error('Unknown state'))};
        tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
    })}finally{db.close()}
}
function readLocal(){
    if(localStorage.getItem('kot-offline-v1')!==null)fail(); // unrecognized historical format: retain source
    const local={};for(const key of KEYS){const text=localStorage.getItem(key);if(text!==null)local[key]=text}
    return local;
}
async function snapshot(){
    const local=readLocal(),state=await readState();
    // IndexedDB is asynchronous: do not pair its state with a generation or
    // legacy queue changed while the transaction was running.
    if(JSON.stringify(local)!==JSON.stringify(readLocal()))fail();
    const raw=JSON.stringify({local,state});validate(raw);return raw;
}
// A newly authorized session cannot replay grants issued to the old one.
function recoveryProjection(raw){
    const {value,account}=validate(raw);
    if(!account)fail();
    if(value.state!==null){
        const s=value.state;
        value.state={generation:s.generation,local_revision:s.local_revision,user:account,paired:s.paired,
            needsRefresh:true,queue:[],conflicts:[...s.conflicts,...s.queue],
            window:{protocol:1,user_id:account.id,role:account.role,timezone:'UTC',
                first:'1970-01-01',last:'1970-01-01',issued_at:'1970-01-01T00:00:00Z',
                expires_at:'1970-01-01T00:00:00Z',tasks:[],events:[]}};
    }
    if(Object.hasOwn(value.local,'kot-offline-v2')){
        const old=JSON.parse(value.local['kot-offline-v2']);
        value.local['kot-offline-v2']=JSON.stringify({user:account,saved:0,items:[],agenda:[],material:[],
            queue:[],legacy_conflicts:[...(old.legacy_conflicts||[]),...old.queue]});
    }
    const projected=JSON.stringify(value);validate(projected);return projected;
}
async function restore(raw,recovering=false){
    const original=validate(raw).value,expected=recovering?recoveryProjection(raw):raw;
    const {value}=validate(expected),prior=JSON.parse(await snapshot());
    // Resume only an exact prior source or exact recovery projection. An
    // unrelated target is never overwritten, even during interrupted recovery.
    for(const [key,text] of Object.entries(prior.local))if(value.local[key]!==text&&(!recovering||original.local[key]!==text))fail();
    const priorState=JSON.stringify(prior.state),nextState=JSON.stringify(value.state);
    if(prior.state!==null&&priorState!==nextState&&(!recovering||priorState!==JSON.stringify(original.state)))fail();
    // Store generation first so a crash after the transaction cannot leave an
    // unreadable partial state. No application document is open yet.
    for(const key of KEYS)if(Object.hasOwn(value.local,key))localStorage.setItem(key,value.local[key]);
    if(value.state!==null&&priorState!==nextState){
        const db=await openState(true);
        try{await new Promise((resolve,reject)=>{
            const tx=db.transaction('state','readwrite'),store=tx.objectStore('state'),req=store.count();
            req.onsuccess=()=>{
                if(prior.state===null){if(req.result!==0)tx.abort();else store.add(value.state,'current');return;}
                if(req.result!==1){tx.abort();return;}
                const check=store.get('current');
                check.onsuccess=()=>{if(JSON.stringify(check.result)!==priorState)tx.abort();else store.put(value.state,'current')};
            };
            tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
        })}finally{db.close()}
    }
    if(await snapshot()!==expected)fail();
}
"""#

    static func migrate(origin: String, profile: String, recovery: Recovery? = nil) async throws {
        guard let source = URL(string: origin + "/"), PrivateOrigin.from(source) == origin,
              let destination = NativeShellRuntime.localURL(origin: origin) else { throw Failure.invalid }
        let rules = try await networkBlocker()
        let old = try await Page.open(url: source, rules: rules, legacy: true)
        let raw: String
        do { raw = try await old.read() } catch { old.close(); throw error }
        old.close()
        guard raw.utf8.count <= 8 * 1024 * 1024,
              let payload = try JSONSerialization.jsonObject(with: Data(raw.utf8)) as? [String: Any],
              let local = payload["local"] as? [String: String],
              local["kot-offline-generation"] != nil || local["kot-offline-v2"] != nil else {
            // A blank/opaque partition must not be interpreted as a successful
            // export from an associated legacy origin.
            throw Failure.invalid
        }
        let state = payload["state"] as? [String: Any]
        let legacy = try local["kot-offline-v2"].map { try JSONSerialization.jsonObject(with: Data($0.utf8)) as? [String: Any] } ?? nil
        let account = (state?["user"] as? [String: Any]) ?? (legacy?["user"] as? [String: Any])
        let allowSessionless = NativeProfileJournal.allowsSessionlessMigration(payload)
        let cookie: NativeShellPolicy.Session?
        let recovering: Bool
        // A pending recovery credential takes precedence over the old
        // WebKit cookie: the destination may already contain the quarantine.
        let staged = try NativeShellVault.readRecovery(profile: profile, origin: origin)
        if let staged {
            guard let account else {
                try NativeShellVault.writeRecovery(nil, profile: profile, origin: origin)
                throw Failure.invalid
            }
            cookie = try await resumeRecovery(origin: origin, profile: profile, account: account, staged: staged, recovery: recovery)
            recovering = true
        } else {
            do {
                cookie = try await migrationSession(origin: origin, account: account, allowSessionless: allowSessionless)
                recovering = false
            } catch Failure.noSession {
                guard let account else { throw Failure.noSession }
                cookie = try await resumeRecovery(origin: origin, profile: profile, account: account, staged: nil, recovery: recovery)
                recovering = true
            }
        }
        let target = try await Page.open(url: destination, rules: rules, legacy: false)
        let expected: String
        do { expected = try await target.restore(raw, recovering: recovering) } catch { target.close(); throw error }
        target.close()
        // Recreate the renderer and read the complete copy, not its JS memory.
        let reopened = try await Page.open(url: destination, rules: rules, legacy: false)
        let copied: String
        do { copied = try await reopened.read() } catch { reopened.close(); throw error }
        reopened.close()
        guard expected == copied else { throw Failure.invalid }
        // Persist the session only after both storage checks; the caller commits
        // the profile marker last. The legacy cookie/store are retained.
        // Recheck the retained source after the destination readback. A changed
        // legacy queue must never be treated as an already migrated snapshot.
        let sourceCheck = try await Page.open(url: source, rules: rules, legacy: true)
        let latest: String
        do { latest = try await sourceCheck.read() } catch { sourceCheck.close(); throw error }
        sourceCheck.close()
        guard latest == raw else { throw Failure.invalid }
        let currentCookie: NativeShellPolicy.Session?
        if recovering, let cookie {
            do { currentCookie = try await checkSession(origin: origin, account: account, cookie: cookie) }
            catch Failure.noSession {
                try NativeShellVault.writeRecovery(nil, profile: profile, origin: origin)
                throw Failure.noSession
            }
        } else {
            currentCookie = try await migrationSession(origin: origin, account: account, allowSessionless: allowSessionless)
        }
        guard currentCookie?.value == cookie?.value,
              UserDefaults.standard.string(forKey: "origin") == origin,
              !UserDefaults.standard.bool(forKey: "erasing") else { throw Failure.invalid }
        try NativeShellVault.write(currentCookie, profile: profile, origin: origin)
    }

    private static func networkBlocker() async throws -> WKContentRuleList {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<WKContentRuleList, Error>) in
            WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "kot-migration-deny-network-v1",
                encodedContentRuleList: #"[{"trigger":{"url-filter":"^https?://"},"action":{"type":"block"}}]"#) { rules, error in
                if let rules { continuation.resume(returning: rules) }
                else { continuation.resume(throwing: error ?? Failure.unavailable) }
            }
        }
    }
    private final class NoRedirect: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    }
    private static func migrationSession(origin: String, account: [String: Any]?, allowSessionless: Bool) async throws -> NativeShellPolicy.Session? {
        do { return try await confirmedSession(origin: origin, account: account) }
        catch Failure.noSession where allowSessionless && account == nil { return nil }
    }
    private static func confirmedSession(origin: String, account: [String: Any]?) async throws -> NativeShellPolicy.Session {
        guard let url = URL(string: origin + "/api/me"), let host = url.host else { throw Failure.invalid }
        let cookies: [HTTPCookie] = await withCheckedContinuation { continuation in
            WKWebsiteDataStore.default().httpCookieStore.getAllCookies { continuation.resume(returning: $0) }
        }
        let matching = cookies.filter { $0.name == NativeShellPolicy.cookieName && $0.domain.lowercased() == host.lowercased() && $0.path == "/" }
        if matching.isEmpty { throw Failure.noSession }
        guard matching.count == 1, let cookie = matching.first, cookie.isSecure, cookie.isHTTPOnly,
              let expires = cookie.expiresDate, NativeShellPolicy.Session.validToken(cookie.value) else { throw Failure.invalid }
        guard expires > Date() else { throw Failure.noSession }
        return try await checkSession(origin: origin, account: account,
            cookie: NativeShellPolicy.Session(value: cookie.value, expires: expires))
    }

    private static func connection() -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false; config.httpCookieStorage = nil; config.urlCredentialStorage = nil
        config.urlCache = nil; config.timeoutIntervalForRequest = 8; config.timeoutIntervalForResource = 15; config.waitsForConnectivity = false
        return URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
    }

    private static func resumeRecovery(origin: String, profile: String, account: [String: Any],
                                       staged: NativeRecoveryRecord?, recovery: Recovery?) async throws -> NativeShellPolicy.Session {
        guard let identity = NativeBridgeValues.identity(account),
              UserDefaults.standard.string(forKey: "origin") == origin,
              !UserDefaults.standard.bool(forKey: "erasing") else { throw Failure.invalid }
        if let staged {
            guard staged.matches(profile: profile, originHash: NativeShellRuntime.digest(Data(origin.utf8)),
                                 id: identity.id, role: identity.role) else {
                try NativeShellVault.writeRecovery(nil, profile: profile, origin: origin)
                throw Failure.invalid
            }
            do { return try await checkSession(origin: origin, account: account, cookie: staged.session) }
            catch Failure.noSession {
                // A proven expired/revoked credential cannot authorize a copy.
                // Keep the source and any inert target; never reuse old grants.
                try NativeShellVault.writeRecovery(nil, profile: profile, origin: origin)
            }
        }
        guard let recovery else { throw Failure.noSession }
        let cookie = try await recoverSession(origin: origin, profile: profile, account: account, recovery: recovery)
        do { return try await checkSession(origin: origin, account: account, cookie: cookie) }
        catch Failure.noSession {
            try NativeShellVault.writeRecovery(nil, profile: profile, origin: origin)
            throw Failure.noSession
        }
    }

    private static func recoverSession(origin: String, profile: String, account: [String: Any], recovery: Recovery) async throws -> NativeShellPolicy.Session {
        guard let identity = NativeBridgeValues.identity(account),
              UserDefaults.standard.string(forKey: "origin") == origin,
              !UserDefaults.standard.bool(forKey: "erasing") else { throw Failure.invalid }
        var fields: [String: Any] = ["device_name": "iOS recovery", "recovery_user_id": identity.id]
        let path: String
        switch recovery {
        case .parent(let username, let password):
            guard identity.role == "parent", !username.isEmpty, username.utf8.count <= 160,
                  !password.isEmpty, password.utf8.count <= 512 else { throw Failure.invalid }
            fields["username"] = username; fields["password"] = password; path = "/api/login"
        case .invitation(let token):
            guard token.range(of: #"\A[A-Za-z0-9_-]{43}\z"#, options: .regularExpression) != nil else { throw Failure.invalid }
            fields["token"] = token; path = "/api/pairing/redeem"
        }
        let payload = try JSONSerialization.data(withJSONObject: fields)
        let url = try NativeShellPolicy.apiURL(origin: origin, target: path, method: "POST", body: payload, csrf: true)
        let session = connection()
        defer { session.invalidateAndCancel() }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 8)
        request.httpMethod = "POST"; request.httpBody = payload
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("1", forHTTPHeaderField: "X-KidOnTrack")
        request.setValue(origin, forHTTPHeaderField: "Origin")
        let (bytes, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse, http.url == url, http.statusCode == 200,
              case .replace(let cookie) = try NativeShellPolicy.cookie(http.value(forHTTPHeaderField: "Set-Cookie"), now: Date()) else { throw Failure.invalid }
        var data = Data()
        for try await byte in bytes { guard data.count < 128 * 1024 else { throw Failure.invalid }; data.append(byte) }
        let verified = try NativeAuthResponse.canonical(path: path, status: http.statusCode,
            type: http.value(forHTTPHeaderField: "Content-Type") ?? "", data: data)
        guard let body = try JSONSerialization.jsonObject(with: verified) as? [String: Any],
              let user = NativeBridgeValues.identity(body["user"]), user.id == identity.id, user.role == identity.role else { throw Failure.invalid }
        // Persist immediately after the validated one-time exchange, before
        // the additional /me round trip or any IndexedDB work. This record is
        // not the active shell vault and must be revalidated online on retry.
        guard UserDefaults.standard.string(forKey: "origin") == origin,
              !UserDefaults.standard.bool(forKey: "erasing") else { throw Failure.invalid }
        let staged = NativeRecoveryRecord(profile: profile, originHash: NativeShellRuntime.digest(Data(origin.utf8)),
                                          id: identity.id, role: identity.role, session: cookie)
        try NativeShellVault.writeRecovery(staged, profile: profile, origin: origin)
        return cookie
    }

    private static func checkSession(origin: String, account: [String: Any]?, cookie: NativeShellPolicy.Session) async throws -> NativeShellPolicy.Session {
        guard cookie.valid(at: Date()), let url = URL(string: origin + "/api/me") else { throw Failure.noSession }
        let session = connection()
        defer { session.invalidateAndCancel() }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 8)
        request.setValue(NativeShellPolicy.cookieName + "=" + cookie.value, forHTTPHeaderField: "Cookie")
        request.setValue("1", forHTTPHeaderField: "X-KidOnTrack")
        let (bytes, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse, http.url == url else { throw Failure.invalid }
        if http.statusCode == 401 { throw Failure.noSession }
        guard http.statusCode == 200 else { throw Failure.invalid }
        var data = Data()
        for try await byte in bytes { guard data.count < 128 * 1024 else { throw Failure.invalid }; data.append(byte) }
        guard let body = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              NativeBridgeValues.migrationAccount(body, expected: account) else { throw Failure.invalid }
        switch try NativeShellPolicy.cookie(http.value(forHTTPHeaderField: "Set-Cookie"), now: Date()) {
        case .unchanged: return cookie
        case .replace(let renewed) where renewed.value == cookie.value: return renewed
        default: throw Failure.invalid
        }
    }

    @MainActor private final class Page: NSObject, WKNavigationDelegate, WKURLSchemeHandler {
        private let url: URL, legacy: Bool, nonce = UUID().uuidString
        private var view: WKWebView?
        private var navigation: CheckedContinuation<Void, Error>?
        private var evaluation: CheckedContinuation<Any, Error>?
        private var requested = false
        private var html: String { "<!doctype html><meta charset=utf-8><meta name=kot-migration content=\"\(nonce)\"><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'\">" }
        init(url: URL, legacy: Bool) { self.url = url; self.legacy = legacy }
        static func open(url: URL, rules: WKContentRuleList, legacy: Bool) async throws -> Page {
            let page = Page(url: url, legacy: legacy)
            let config = WKWebViewConfiguration(); config.websiteDataStore = .default()
            config.userContentController.add(rules)
            if !legacy { config.setURLSchemeHandler(page, forURLScheme: NativeShellPolicy.scheme) }
            let web = WKWebView(frame: .zero, configuration: config); page.view = web; web.navigationDelegate = page
            do {
                try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
                    page.navigation = continuation
                    DispatchQueue.main.asyncAfter(deadline: .now()+15) { page.finishNavigation(Failure.timeout) }
                    if legacy { web.loadHTMLString(page.html, baseURL: url) }
                    else { web.load(URLRequest(url: url)) }
                }
                return page
            } catch { page.close(); throw error }
        }
        func close() {
            finishNavigation(Failure.unavailable)
            finishEvaluation(.failure(Failure.unavailable))
            view?.navigationDelegate = nil; view?.stopLoading(); view = nil
        }
        private func finishNavigation(_ error: Error?) {
            guard let continuation = navigation else { return }; navigation = nil
            if let error { continuation.resume(throwing: error) } else { continuation.resume() }
        }
        private func finishEvaluation(_ result: Result<Any, Error>) {
            guard let continuation = evaluation else { return }; evaluation = nil; continuation.resume(with: result)
        }
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            // Only the first native local navigation, never a link or redirect.
            guard !requested, navigation != nil, action.targetFrame?.isMainFrame == true,
                  action.navigationType == .other, action.request.url == url else { decisionHandler(.cancel); finishNavigation(Failure.invalid); return }
            requested = true; decisionHandler(.allow)
        }
        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { finishNavigation(nil) }
        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { finishNavigation(error) }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { finishNavigation(error) }
        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { finishNavigation(Failure.unavailable); finishEvaluation(.failure(Failure.unavailable)) }
        func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
            guard !legacy, task.request.url == url, task.request.httpMethod == "GET",
                  let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type":"text/html; charset=utf-8", "Cache-Control":"no-store"]) else { task.didFailWithError(Failure.invalid); return }
            task.didReceive(response); task.didReceive(Data(html.utf8)); task.didFinish()
        }
        func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) { }
        private func run(_ mode: String, raw: String = "", recovering: Bool = false) async throws -> Any {
            guard let view, evaluation == nil else { throw Failure.unavailable }
            let script = #"""
if(window!==window.top||location.href!==expected||document.querySelector('meta[name=kot-migration]')?.content!==nonce)throw Error('Wrong document');
if(legacy&&(location.origin!==expected.slice(0,-1)||self.origin!==location.origin))throw Error('Wrong origin');
"""# + "\n" + NativeProfileMigration.storageScript + "\n" + #"""
if(mode==='read')return await snapshot();
await restore(raw,recovering);return recovering?recoveryProjection(raw):raw;
"""#
            return try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Any, Error>) in
                evaluation = continuation
                DispatchQueue.main.asyncAfter(deadline: .now()+20) { self.finishEvaluation(.failure(Failure.timeout)) }
                KOTRunMigrationScript(view, script, ["expected":url.absoluteString,"nonce":nonce,"legacy":legacy,"mode":mode,"raw":raw,"recovering":recovering]) { value, error in
                    if let error { self.finishEvaluation(.failure(error)) }
                    else if let value { self.finishEvaluation(.success(value)) }
                    else { self.finishEvaluation(.failure(Failure.invalid)) }
                }
            }
        }
        func read() async throws -> String { guard let raw = try await run("read") as? String else { throw Failure.invalid }; return raw }
        func restore(_ raw: String, recovering: Bool) async throws -> String {
            guard let expected = try await run("restore", raw: raw, recovering: recovering) as? String else { throw Failure.invalid }
            return expected
        }
    }
}
