import Foundation

@main struct Contracts {
    @MainActor static func authenticationDrain() async throws {
        typealias Auth = NativeShellPolicy.Authentication
        precondition(Auth.route(method: "POST", path: "/api/login") == .login)
        precondition(Auth.route(method: "POST", path: "/api/pairing/redeem") == .pairing)
        precondition(Auth.route(method: "POST", path: "/api/logout") == .logout)
        precondition(Auth.route(method: "GET", path: "/api/login") == nil)
        precondition(Auth.route(method: "POST", path: "/api/pairing") == nil)
        var checks = 5
        for transition in Auth.allCases {
            precondition(transition.canReserve(active: 0, mutations: 0)); checks += 1
            precondition(transition.canReserve(active: 8, mutations: 0)); checks += 1
            precondition(transition.canReserve(active: 2, mutations: 1) == (transition == .logout)); checks += 1
            precondition(!transition.canReserve(active: 0, mutations: 1)); checks += 1
            precondition(!transition.canReserve(active: -1, mutations: 0)); checks += 1
            precondition(!transition.canReserve(active: 1, mutations: -1)); checks += 1
            var state = NativeShellPolicy.DocumentState()
            state.navigationCommitted(); state.markStorageReady()
            let requestedEpoch = state.epoch
            var active = 2
            let finishing = Task { @MainActor in
                try await Task.sleep(nanoseconds: 20_000_000)
                active -= 1
                try await Task.sleep(nanoseconds: 20_000_000)
                active -= 1
            }
            try await NativeShellPolicy.drainForAuthentication(current: { state.canDispatch(requestedEpoch) }, active: { active })
            precondition(active == 0 && state.canDispatch(requestedEpoch)); checks += 1
            try await finishing.value
            active = 1
            let navigation = Task { @MainActor in
                try await Task.sleep(nanoseconds: 20_000_000)
                state.navigationStarted(); state.navigationCommitted(); state.markStorageReady(); active = 0
            }
            do {
                try await NativeShellPolicy.drainForAuthentication(current: { state.canDispatch(requestedEpoch) }, active: { active })
                fatalError("stale authentication dispatched")
            } catch NativeShellPolicy.Rejected.request { checks += 1 }
            try await navigation.value
            do {
                try await NativeShellPolicy.drainForAuthentication(current: { true }, active: { 1 }, timeout: .milliseconds(10))
                fatalError("unbounded authentication drain")
            } catch NativeShellPolicy.Rejected.request { checks += 1 }
            let cancelled = Task { @MainActor in
                try await NativeShellPolicy.drainForAuthentication(current: { true }, active: { 1 })
            }
            cancelled.cancel()
            do { try await cancelled.value; fatalError("cancelled authentication dispatched") }
            catch is CancellationError { checks += 1 }
        }
        print("iOS authentication reservation and drain: \(checks) contracts PASS")
    }
    @MainActor static func main() async throws {
        let host = String(repeating: "a", count: 64), origin = "https://family.home.arpa:8443"
        let root = URL(string: "kot-shell://" + host + "/#pair=fixture")!
        precondition(NativeShellPolicy.document(root,host:host))
        for address in ["https://"+host+"/", "kot-shell://other/", "kot-shell://user@"+host+"/", "kot-shell://"+host+":9/", "kot-shell://"+host+"/api/me"] {
            precondition(!NativeShellPolicy.document(URL(string:address)!,host:host),address)
        }
        for target in ["/", "/static/app.js?v=1", "/manifest.webmanifest", "/static/locales/fr.json", "/calendar-oauth?code=fixture&state=fixture"] { precondition(NativeShellPolicy.asset(target) != nil,target) }
        for target in ["/api/me", "/sw.js", "/static/../app.js", "/static/%2e%2e/app.js", "//other/app.js", "/static/app.js?", "/static/app.js?v=a?b"] { precondition(NativeShellPolicy.asset(target) == nil,target) }
        let get = try NativeShellPolicy.apiURL(origin:origin,target:"/api/family/agenda?child_id=2&name=a%20b",method:"GET",body:nil,csrf:false)
        precondition(get.absoluteString==origin+"/api/family/agenda?child_id=2&name=a%20b")
        let body=Data("{\"completed\":true}".utf8)
        _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/occurrences/1",method:"PUT",body:body,csrf:true)
        _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/logout",method:"POST",body:nil,csrf:true)
        func reject(_ action: () throws -> Void) { do { try action(); fatalError("accepted invalid fixture") } catch {} }
        for method in ["GET", "POST"] {
            let setup = try NativeShellPolicy.apiURL(origin: origin, target: "/api/installation", method: method,
                                                     body: method == "POST" ? Data("{}".utf8) : nil, csrf: true)
            precondition(setup.absoluteString == origin + "/api/installation")
            precondition(NativeShellPolicy.Authentication.route(method: method, path: setup.path) == nil)
        }
        reject { _ = try NativeShellPolicy.apiURL(origin: origin, target: "/api/installation", method: "POST", body: body, csrf: false) }
        for target in ["//evil.invalid/api/me", "https://evil.invalid/api/me", "/api/../static/app.js", "/api/%2e%2e/static/app.js", "/api/%2fstatic/app.js", "/api//me", "/api/me#x", "/api/me\\x", "/api/", "/api/me/", "/api/me?x=hello world"] {
            reject { _ = try NativeShellPolicy.apiURL(origin:origin,target:target,method:"GET",body:nil,csrf:false) }
        }
        reject { _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/me",method:"GET",body:body,csrf:true) }
        reject { _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/me",method:"PUT",body:body,csrf:false) }
        reject { _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/me",method:"DELETE",body:body,csrf:true) }
        reject { _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/me",method:"CONNECT",body:nil,csrf:true) }
        reject { _ = try NativeShellPolicy.apiURL(origin:origin,target:"/api/me",method:"PUT",body:Data("bad".utf8),csrf:true) }
        let now=Date(timeIntervalSince1970:100), token=String(repeating:"a",count:43)
        let attrs="; HttpOnly; Max-Age=86400; Path=/; SameSite=strict; Secure"
        let valid=try NativeShellPolicy.cookie("myroutine_session="+token+attrs,now:now)
        precondition(valid == .replace(.init(value:token,expires:now.addingTimeInterval(86400))))
        let removed=try NativeShellPolicy.cookie("myroutine_session=\"\"; expires=Fri, 04 Dec 2026 22:00:00 GMT; HttpOnly; Max-Age=0; Path=/; SameSite=strict; Secure",now:now)
        precondition(removed == .clear)
        let absent=try NativeShellPolicy.cookie(nil,now:now);precondition(absent == .unchanged)
        for invalid in ["other="+token+attrs, "myroutine_session=short"+attrs, "myroutine_session="+token+attrs+"; Domain=home.arpa", "myroutine_session="+token+attrs+"; Secure", "myroutine_session="+token+attrs.replacingOccurrences(of:"; Secure",with:""), "myroutine_session="+token+attrs.replacingOccurrences(of:"HttpOnly; ",with:""), "myroutine_session="+token+attrs.replacingOccurrences(of:"strict",with:"lax"), "myroutine_session="+token+attrs.replacingOccurrences(of:"86400",with:"9999999999")] {
            reject { _ = try NativeShellPolicy.cookie(invalid,now:now) }
        }
        var checks = 0
        func check(_ condition: Bool) { precondition(condition); checks += 1 }
        var state = NativeShellPolicy.DocumentState()
        check(!state.canDispatch(state.epoch))
        state.markStorageReady()
        state.navigationCommitted()
        check(!state.canDispatch(state.epoch))
        state.markStorageReady()
        let first = state.epoch
        check(state.canDispatch(first))
        state.navigationStarted()
        check(!state.canDispatch(first))
        check(!state.canDispatch(state.epoch))
        state.navigationCommitted()
        state.markStorageReady()
        check(!state.canDispatch(first))
        let second = state.epoch
        check(state.canDispatch(second))
        state.invalidateRequests()
        check(!state.canDispatch(second))
        check(state.canDispatch(state.epoch))
        let parse = NativeShellPolicy.bridgeMessage
        check(try parse(["kind":"storageReady"]) == .storageReady)
        check(try parse(["kind":"backupExport","userId":1]) == .backupExport(userID:1))
        check(try parse(["kind":"backupExport","userId":9_007_199_254_740_991 as Int]) == .backupExport(userID:9_007_199_254_740_991))
        check(try parse(["kind":"cancelBackup"]) == .cancelBackup)
        for value: Any in [true, false, 0, -1, 1.5, "1", NSNull(), 9_007_199_254_740_992 as Int] {
            reject { _ = try parse(["kind":"backupExport","userId":value]) }; checks += 1
        }
        reject { _ = try parse(["kind":"backupExport","userId":1,"destination":"/tmp/forbidden"]) }; checks += 1
        reject { _ = try parse(["kind":"backupExport"]) }; checks += 1
        reject { _ = try parse(["kind":"cancelBackup","userId":1]) }; checks += 1
        let fetch: [String: Any] = ["kind":"fetch", "target":"/api/me", "method":"GET", "csrf":false, "body":NSNull()]
        check(try parse(fetch) == .fetch(target:"/api/me", method:"GET", csrf:false, payload:nil))
        var post = fetch
        post["method"] = "POST"; post["csrf"] = true; post["body"] = "{}"
        check(try parse(post) == .fetch(target:"/api/me", method:"POST", csrf:true, payload:Data("{}".utf8)))
        for value: Any in [1, 0, "true", NSNull()] {
            var bad = fetch; bad["csrf"] = value
            reject { _ = try parse(bad) }; checks += 1
        }
        for key in fetch.keys {
            var bad = fetch; bad.removeValue(forKey:key)
            reject { _ = try parse(bad) }; checks += 1
        }
        for (key, value): (String, Any) in [("extra",true), ("target",String(repeating:"a",count:16_385)), ("body",42), ("body",String(repeating:"a",count:NativeShellPolicy.maxRequest+1))] {
            var bad = fetch; bad[key] = value
            reject { _ = try parse(bad) }; checks += 1
        }
        reject { _ = try parse(["kind":"storageReady","extra":true]) }; checks += 1
        let response = NativeShellPolicy.responseType
        func acceptResponse(_ valid: Bool) { precondition(valid) }
        acceptResponse(try response("GET", 200, nil, 1) == "application/octet-stream")
        acceptResponse(try response("GET", 200, "application/json", NativeShellPolicy.maxResponse) == "application/json")
        acceptResponse(try response("HEAD", 200, "text/plain", 0) == "text/plain")
        acceptResponse(try response("GET", 204, nil, 0) == "application/octet-stream")
        acceptResponse(try response("POST", 205, nil, 0) == "application/octet-stream")
        acceptResponse(try response("GET", 400, String(repeating: "a", count: 256), 1).count == 256)
        for (method, status, type, bytes): (String, Int, String?, Int) in [
            ("GET", 199, nil, 0), ("GET", 302, nil, 0), ("GET", 600, nil, 0),
            ("GET", 200, nil, -1), ("GET", 200, nil, NativeShellPolicy.maxResponse+1),
            ("HEAD", 200, nil, 1), ("GET", 204, nil, 1), ("POST", 205, nil, 1),
            ("GET", 200, "", 0), ("GET", 200, "text/é", 0), ("GET", 200, "a\n", 0),
            ("GET", 200, String(repeating: "a", count: 257), 0)] {
            reject { _ = try response(method, status, type, bytes) }
        }
        print("iOS native response admission: 18 contracts PASS")
        print("iOS document epoch and bridge grammar: \(checks) contracts PASS")
        print("iOS native origin, API and cookie contracts PASS")
        try await authenticationDrain()
    }
}
