import Foundation

@main
struct IOSShellContracts {
    static func main() {
        let bundle = "b476e3f55362a03f42216050ee33e57cc80de6d18f889964dc79841c361955ff"
        let pin = "68d4093162490397c65df1ded11cae45a90eeff1068e506b8dad85d4791666ef"
        let worker = "2ab3fe48e0be235574537de757332090747cc0efab789600488bd65722f21486"
        let signature = "2rMraW/EWc+3Oodf9mkL0JeAjSf0jHg0/6mdDgAYdCWu1pFAVGTOoj4JAQjUJM5INPXmg/5Mj5Ez+7HEUOC8Dg=="
        let raw = "13d4218479fe42e673bbce485bbfcd62f5573eb9d14071372f4c1aed166cc93c"
        let chars = Array(raw.utf8)
        let key = Data(stride(from: 0, to: chars.count, by: 2).map {
            UInt8(String(bytes: chars[$0...$0+1], encoding: .ascii)!, radix: 16)!
        })
        let assets = [ShellVerifier.Asset(url: "/", bytes: 4, sha256: "4ea140588150773ce3aace786aeef7f4049ce100fa649c94fbbddb960f1da942"),
            ShellVerifier.Asset(url: "/static/app.js?v=1", bytes: 6, sha256: "21a0270b7f66a1e4c25933f13a1e5a1bbb4757578072930c8189131f9c6aaae1")]
        let files = ["/":"home", "/static/app.js?v=1":"script", "/sw.js":"worker\n"]
        func check(_ inventory: [ShellVerifier.Asset], _ source: [String:String], _ sig: String, _ expected: String) -> Bool {
            ShellVerifier.verify(assets: inventory, workerHash: worker, signatureFormat: "kidontrack-web-shell-ed25519-v1",
                declaredBundle: bundle, declaredKey: pin, signature: sig, rawKey: key, expectedKey: pin, expectedBundle: expected) {
                    guard let text = source[$0] else { throw CocoaError(.fileNoSuchFile) }
                    return InputStream(data: Data(text.utf8))
                }
        }
        precondition(check(assets, files, signature, bundle))
        var altered = files; altered["/"] = "hack"
        precondition(!check(assets, altered, signature, bundle))
        altered = files; altered["/sw.js"] = "worker!\n"
        precondition(!check(assets, altered, signature, bundle))
        altered = files; altered.removeValue(forKey: "/static/app.js?v=1")
        precondition(!check(assets, altered, signature, bundle))
        precondition(!check(Array(assets.reversed()), files, signature, bundle))
        precondition(!check([assets[0],assets[0]], files, signature, bundle))
        precondition(!check(assets, files, "A"+signature.dropFirst(), bundle))
        precondition(!check(assets, files, signature, String(repeating:"0", count:64)))
        print("iOS shell signature contracts: PASS")
    }
}
