import Foundation

@main struct Contracts {
    static func main() throws {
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
        print("iOS native origin, API and cookie contracts PASS")
    }
}
