// Safari Web Extension handler for "Open in QuantiSheet" (Dec 4, Mac port
// draft). Safari doesn't start a native-messaging host program the way
// Chrome does. The extension's JavaScript calls
//     browser.runtime.sendNativeMessage(message)
// and Safari delivers `message` to this handler inside the containing app
// (QuantiSheet.app/Contents/PlugIns/QuantiSheetSafari.appex).
//
// This handler speaks the SAME JSON protocol as app/browserhost.py:
//     {"type": "hello"}                  -> {"ok": true, "version": "..."}
//     {"type": "begin", "name": "..."}   -> {"ok": true}
//     {"type": "data", "b64": "..."}     -> {"ok": true, "got": <bytes>}
//     {"type": "end", "marks"?: {...}}   -> {"ok": true, "path": "..."}
//     {"type": "abort"}                  -> {"ok": true}
// and relays each message, unchanged, to the QuantiSheet desktop app over
// a Unix-domain socket in the shared App Group container:
//     <App Group container>/browserhost.sock
// (app side: app/safaribridge.py, to be written). Each message and reply
// is framed like Chrome's native messaging: 4-byte little-endian length,
// then UTF-8 JSON.
//
// DRAFT: not compiled yet (needs Xcode on a macOS runner).

import Foundation
import Darwin
import SafariServices

let appGroup = "U92FU2PF24.com.quantisheet"
let socketName = "browserhost.sock"

class SafariWebExtensionHandler: NSObject, NSExtensionRequestHandling {
    func beginRequest(with context: NSExtensionContext) {
        let item = context.inputItems.first as? NSExtensionItem
        let message = item?.userInfo?[SFExtensionMessageKey]
        var reply: [String: Any] = ["ok": false, "error": "bad message"]
        if let dict = message as? [String: Any],
           let data = try? JSONSerialization.data(withJSONObject: dict) {
            do {
                reply = try Relay.shared.send(data)
            } catch {
                reply = ["ok": false,
                         "error": "QuantiSheet isn't reachable: \(error)"]
            }
        }
        let response = NSExtensionItem()
        response.userInfo = [SFExtensionMessageKey: reply]
        context.completeRequest(returningItems: [response],
                                completionHandler: nil)
    }
}

enum RelayError: Error { case noContainer, connect, io }

/// One connection to the QuantiSheet app, kept open across messages so a
/// PDF sent in pieces ("begin", many "data", "end") stays one transfer.
final class Relay {
    static let shared = Relay()
    private var fd: Int32 = -1
    private let lock = NSLock()

    private func socketPath() throws -> String {
        guard let url = FileManager.default
            .containerURL(forSecurityApplicationGroupIdentifier: appGroup)
        else { throw RelayError.noContainer }
        return url.appendingPathComponent(socketName).path
    }

    private func connect() throws {
        if fd >= 0 { return }
        let path = try socketPath()
        let s = socket(AF_UNIX, SOCK_STREAM, 0)
        guard s >= 0 else { throw RelayError.connect }
        var addr = sockaddr_un()
        addr.sun_family = sa_family_t(AF_UNIX)
        let bytes = Array(path.utf8)
        // sun_path must hold the bytes and a trailing NUL.
        guard bytes.count < MemoryLayout.size(ofValue: addr.sun_path) else {
            close(s); throw RelayError.connect
        }
        withUnsafeMutableBytes(of: &addr.sun_path) { buf in
            for (i, b) in bytes.enumerated() { buf[i] = b }
            buf[bytes.count] = 0
        }
        let rc = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                Darwin.connect(s, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard rc == 0 else { close(s); throw RelayError.connect }
        fd = s
    }

    func send(_ json: Data) throws -> [String: Any] {
        lock.lock(); defer { lock.unlock() }
        do {
            return try sendOnce(json)
        } catch {
            drop()
            return try sendOnce(json)
        }
    }

    private func sendOnce(_ json: Data) throws -> [String: Any] {
        try connect()
        var len = UInt32(json.count).littleEndian
        var frame = Data(bytes: &len, count: 4)
        frame.append(json)
        try writeAll(frame)
        let head = try readExact(4)
        let n = head.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }
            .littleEndian
        let body = try readExact(Int(n))
        let obj = try JSONSerialization.jsonObject(with: body)
        return (obj as? [String: Any]) ?? ["ok": false]
    }

    private func writeAll(_ data: Data) throws {
        try data.withUnsafeBytes { buf in
            var sent = 0
            while sent < buf.count {
                let n = Darwin.write(fd, buf.baseAddress! + sent,
                                     buf.count - sent)
                if n <= 0 { drop(); throw RelayError.io }
                sent += n
            }
        }
    }

    private func readExact(_ count: Int) throws -> Data {
        var out = Data(count: count)
        var got = 0
        try out.withUnsafeMutableBytes { buf in
            while got < count {
                let n = Darwin.read(fd, buf.baseAddress! + got, count - got)
                if n <= 0 { drop(); throw RelayError.io }
                got += n
            }
        }
        return out
    }

    private func drop() {
        if fd >= 0 { close(fd) }
        fd = -1
    }
}
