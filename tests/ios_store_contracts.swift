import Foundation
import CryptoKit

@main
struct IOSStoreContracts {
    static func main() throws {
        let bundle = "b476e3f55362a03f42216050ee33e57cc80de6d18f889964dc79841c361955ff"
        let pin = "68d4093162490397c65df1ded11cae45a90eeff1068e506b8dad85d4791666ef"
        let worker = "2ab3fe48e0be235574537de757332090747cc0efab789600488bd65722f21486"
        let signature = "2rMraW/EWc+3Oodf9mkL0JeAjSf0jHg0/6mdDgAYdCWu1pFAVGTOoj4JAQjUJM5INPXmg/5Mj5Ez+7HEUOC8Dg=="
        let chars = Array("13d4218479fe42e673bbce485bbfcd62f5573eb9d14071372f4c1aed166cc93c".utf8)
        let key = Data(stride(from:0,to:chars.count,by:2).map {
            UInt8(String(bytes:chars[$0...$0+1],encoding:.ascii)!,radix:16)!
        })
        let fm = FileManager.default
        let tmp = fm.temporaryDirectory.appendingPathComponent("kot-store-"+UUID().uuidString)
        try fm.createDirectory(at:tmp,withIntermediateDirectories:false)
        defer { try? fm.removeItem(at:tmp) }
        let candidate = tmp.appendingPathComponent("candidate")
        let root = tmp.appendingPathComponent("store")
        let assets = candidate.appendingPathComponent("assets")
        try fm.createDirectory(at:assets,withIntermediateDirectories:true)
        try fm.createDirectory(at:root,withIntermediateDirectories:false)
        func bytes(_ s: String) -> Data { Data(s.utf8) }
        func assetName(_ url: String) -> String {
            SHA256.hash(data:bytes(url)).map { String(format:"%02x",$0) }.joined()
        }
        func check(_ condition: Bool, _ label: String) { precondition(condition,label) }
        func reject(_ label: String, _ operation: () throws -> Void) {
            do { try operation() } catch { return }
            fatalError("Unexpected success: "+label)
        }
        let manifest = ["KOT-SHELL-PACKAGE-1",bundle,pin,signature,worker,"2",
            "4 4ea140588150773ce3aace786aeef7f4049ce100fa649c94fbbddb960f1da942 /",
            "6 21a0270b7f66a1e4c25933f13a1e5a1bbb4757578072930c8189131f9c6aaae1 /static/app.js?v=1",""]
        try bytes(manifest.joined(separator:"\n")).write(to:candidate.appendingPathComponent("manifest.kot"))
        try bytes("worker\n").write(to:candidate.appendingPathComponent("worker.js"))
        try bytes("home").write(to:assets.appendingPathComponent(assetName("/")))
        try bytes("script").write(to:assets.appendingPathComponent(assetName("/static/app.js?v=1")))
        let store = try VerifiedShellStore(privateDirectory:root)
        let marker = root.appendingPathComponent("active")
        let wrongPin = String(repeating:"0",count:64)
        reject("wrong pin") { _ = try store.install(candidate,rawKey:key,expectedKey:wrongPin,expectedBundle:bundle) }
        check(try fm.contentsOfDirectory(atPath:root.path).isEmpty,"failed install leaves no generation")
        let a = try store.install(candidate,rawKey:key,expectedKey:pin,expectedBundle:bundle)
        let b = try store.install(candidate,rawKey:key,expectedKey:pin,expectedBundle:bundle)
        check(a != b && !fm.fileExists(atPath:marker.path),"install never selects")
        reject("no marker") { _ = try store.load(rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        let explicit = try store.loadGeneration(b,rawKey:key,expectedKey:pin,expectedBundle:bundle)
        check(try explicit.readAsset("/") == bytes("home"),"explicit verified read")
        check(!fm.fileExists(atPath:marker.path),"explicit load does not select")
        reject("unknown URL") { _ = try explicit.readAsset("/api/me") }
        try store.select(a,rawKey:key,expectedKey:pin,expectedBundle:bundle)
        let selected = try store.load(rawKey:key,expectedKey:pin,expectedBundle:bundle)
        check(try selected.readWorker() == bytes("worker\n"),"worker verified")
        check(try selected.readAsset("/static/app.js?v=1") == bytes("script"),"asset verified")
        let originalMarker = try Data(contentsOf:marker)
        let damaged = root.appendingPathComponent(a).appendingPathComponent("assets").appendingPathComponent(assetName("/"))
        try bytes("hack").write(to:damaged)
        reject("corrupt returned bytes") { _ = try selected.readAsset("/") }
        reject("corrupt selected generation") { _ = try store.load(rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        reject("corrupt selection") { try store.select(a,rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        check(try store.findVerifiedGeneration(rawKey:key,expectedKey:pin,expectedBundle:bundle) == b,"recover exact intact generation")
        check(try Data(contentsOf:marker) == originalMarker,"recovery never changes marker")
        try fm.removeItem(at:marker)
        try fm.createSymbolicLink(at:marker,withDestinationURL:tmp.appendingPathComponent("missing"))
        reject("dangling marker symlink") { try store.select(b,rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        check(try fm.destinationOfSymbolicLink(atPath:marker.path) == tmp.appendingPathComponent("missing").path,"dangling link unchanged")
        try fm.removeItem(at:marker)
        try store.select(b,rawKey:key,expectedKey:pin,expectedBundle:bundle)
        check(try store.load(rawKey:key,expectedKey:pin,expectedBundle:bundle).bundleID == bundle,"explicit recovery")
        for _ in 0..<3 { _ = try store.install(candidate,rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        reject("bounded candidate count") { _ = try store.findVerifiedGeneration(rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        let intact = try store.load(rawKey:key,expectedKey:pin,expectedBundle:bundle)
        let moved = tmp.appendingPathComponent("moved")
        try fm.moveItem(at:root,to:moved)
        try fm.createSymbolicLink(at:root,withDestinationURL:moved)
        reject("loaded asset via redirected root") { _ = try intact.readAsset("/") }
        reject("loaded worker via redirected root") { _ = try intact.readWorker() }
        reject("redirected root install") { _ = try store.install(candidate,rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        reject("redirected root select") { try store.select(b,rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        reject("redirected root load") { _ = try store.load(rawKey:key,expectedKey:pin,expectedBundle:bundle) }
        try fm.removeItem(at:root)
        try fm.moveItem(at:moved,to:root)
        check(try intact.readAsset("/") == bytes("home"),"intact root remains usable")
        print("iOS signed generation store contracts: PASS")
    }
}
