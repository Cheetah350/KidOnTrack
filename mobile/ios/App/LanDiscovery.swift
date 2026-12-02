import Foundation
import Combine
import Darwin

/// Main-run-loop Bonjour browsing. No HTTP request or trust decision is made here.
final class LanDiscovery: NSObject, ObservableObject, NetServiceBrowserDelegate, NetServiceDelegate {
    private static let serviceType = "_kidontrack._tcp."
    @Published private(set) var hints: [String] = []
    @Published private(set) var running = false
    @Published private(set) var completed = false
    private var browser: NetServiceBrowser?
    private var timer: Timer?
    private var pending: [NetService] = []
    private var current: NetService?
    private var seen = Set<String>()

    func start() {
        guard !running else { return }
        hints = []; pending = []; seen = []; completed = false; running = true
        let browser = NetServiceBrowser()
        self.browser = browser
        browser.delegate = self
        timer = Timer.scheduledTimer(withTimeInterval: 8, repeats: false) { [weak self] _ in
            self?.finish(deliver: true)
        }
        browser.searchForServices(ofType: Self.serviceType, inDomain: "local.")
    }

    func cancel() { finish(deliver: false) }

    private func finish(deliver: Bool) {
        guard running else { return }
        running = false
        timer?.invalidate(); timer = nil
        browser?.delegate = nil; browser?.stop(); browser = nil
        current?.delegate = nil; current?.stop(); current = nil
        pending.removeAll(); seen.removeAll()
        if !deliver { hints = [] }
        completed = deliver
    }

    func netServiceBrowser(_ browser: NetServiceBrowser, didFind service: NetService, moreComing: Bool) {
        guard running, self.browser === browser, seen.count < 16,
              service.type == Self.serviceType,
              seen.insert(service.name).inserted else { return }
        pending.append(service)
        resolveNext()
    }

    func netServiceBrowser(_ browser: NetServiceBrowser, didNotSearch errorDict: [String: NSNumber]) {
        if self.browser === browser { finish(deliver: true) }
    }

    private func resolveNext() {
        guard running, current == nil, !pending.isEmpty else { return }
        let service = pending.removeFirst()
        current = service
        service.delegate = self
        service.resolve(withTimeout: 2)
    }

    private static func ipv4(_ data: Data) -> String? {
        guard data.count == MemoryLayout<sockaddr_in>.size else { return nil }
        var socket = sockaddr_in()
        _ = withUnsafeMutableBytes(of: &socket) { data.copyBytes(to: $0) }
        guard Int32(socket.sin_family) == AF_INET else { return nil }
        var address = socket.sin_addr
        var output = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
        let result = output.withUnsafeMutableBufferPointer { buffer in
            inet_ntop(AF_INET, &address, buffer.baseAddress, socklen_t(buffer.count))
        }
        guard result != nil else { return nil }
        return String(cString: output)
    }

    func netServiceDidResolveAddress(_ sender: NetService) {
        guard running, current === sender else { return }
        if let record = sender.txtRecordData() {
            let txt = NetService.dictionary(fromTXTRecord: record)
            if txt["v"] == Data([49]), let raw = txt["origin"], raw.count <= 240,
               let origin = String(data: raw, encoding: .ascii) {
                for address in sender.addresses ?? [] {
                    if let ip = Self.ipv4(address),
                       let hint = PrivateOrigin.discoveryHint(origin, resolved: ip, port: sender.port),
                       !hints.contains(hint) {
                        hints = (hints + [hint]).sorted()
                    }
                }
            }
        }
        advance(sender)
    }

    func netService(_ sender: NetService, didNotResolve errorDict: [String: NSNumber]) {
        advance(sender)
    }

    private func advance(_ sender: NetService) {
        guard current === sender else { return }
        sender.delegate = nil; sender.stop(); current = nil
        resolveNext()
    }
}
