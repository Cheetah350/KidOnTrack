import Foundation

@main
struct PackageContracts {
    static func main() throws {
        let bundle = "b476e3f55362a03f42216050ee33e57cc80de6d18f889964dc79841c361955ff"
        let pin = "68d4093162490397c65df1ded11cae45a90eeff1068e506b8dad85d4791666ef"
        let worker = "2ab3fe48e0be235574537de757332090747cc0efab789600488bd65722f21486"
        let signature = "2rMraW/EWc+3Oodf9mkL0JeAjSf0jHg0/6mdDgAYdCWu1pFAVGTOoj4JAQjUJM5INPXmg/5Mj5Ez+7HEUOC8Dg=="
        let root = "4 4ea140588150773ce3aace786aeef7f4049ce100fa649c94fbbddb960f1da942 /"
        let script = "6 21a0270b7f66a1e4c25933f13a1e5a1bbb4757578072930c8189131f9c6aaae1 /static/app.js?v=1"
        let lines = ["KOT-SHELL-PACKAGE-1",bundle,pin,signature,worker,"2",root,script,""]
        func bytes(_ values: [String]) -> Data { Data(values.joined(separator:"\n").utf8) }
        func reject(_ text: Data) { precondition((try? ShellPackageMetadata.parse(text)) == nil) }
        func replace(_ index: Int, _ value: String) -> Data { var copy=lines; copy[index]=value; return bytes(copy) }
        let metadata=try ShellPackageMetadata.parse(bytes(lines))
        precondition(metadata.bundle == bundle && metadata.assets.count == 2 && metadata.assets[1].url == "/static/app.js?v=1")
        for malformed in [replace(0,"KOT-SHELL-PACKAGE-2"),replace(1,bundle.uppercased()),replace(3,"A"+signature.dropFirst(2)),
                          replace(5,"02"),replace(5,"257"),replace(6,root.replacingOccurrences(of:"4 ",with:"04 ")),
                          replace(7,root),replace(7,script.replacingOccurrences(of:"/static/app.js?v=1",with:"/static/../app.js")),
                          replace(7,script.replacingOccurrences(of:"/static/app.js?v=1",with:"/static//app.js")),
                          replace(7,script.replacingOccurrences(of:"/static/app.js?v=1",with:"/static/app.js?")),
                          replace(6,root.replacingOccurrences(of:"4 ",with:"8388608 ")),
                          replace(6,root+"?x=1"),bytes(Array(lines.dropLast())),bytes(lines+["extra"]),
                          Data(repeating:32,count:512*1024+1),Data([255,0,10])] { reject(malformed) }
        // Duplicate mapped paths are invalid even with distinct literal URLs.
        let manifest = "2 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a /manifest.webmanifest"
        let aliases = [
            Array(lines.prefix(5)) + ["2",root,root+"static/index.html",""],
            Array(lines.prefix(5)) + ["3",root,script,script.replacingOccurrences(of:"v=1",with:"v=2"),""],
            Array(lines.prefix(5)) + ["3",root,manifest,manifest.replacingOccurrences(of:"/manifest.webmanifest",with:"/static/manifest.webmanifest"),""]
        ]
        let accepted = aliases.filter { (try? ShellPackageMetadata.parse(bytes($0))) != nil }.count
        precondition(accepted == 0, "accepted \(accepted) duplicate physical paths")
        let generation=bundle+"-"+UUID().uuidString.lowercased()
        precondition(ShellPackageMetadata.generation(generation,bundle:bundle))
        precondition(!ShellPackageMetadata.generation(generation,bundle:pin))
        precondition(!ShellPackageMetadata.generation("../"+generation,bundle:bundle))
        print("Swift native package grammar: 23 contracts PASS")
    }
}
