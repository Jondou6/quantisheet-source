import Foundation
import WebKit

/// Serves the bundled web build (folder reference "WebContent") under the
/// custom scheme qs-app://app/ . A custom scheme gives the page a normal
/// origin, so fetch(), ES modules (viewer.mjs, pdf.mjs), the PDF.js worker
/// and Pyodide's WebAssembly load the same way as from https. file:// would
/// have a null origin and break them. The origin is stable, so the web
/// app's IndexedDB "Recent jobs" and localStorage survive relaunches.
final class BundledWebSchemeHandler: NSObject, WKURLSchemeHandler {
    static let scheme = "qs-app"
    static let host = "app"
    static let startURL = URL(string: "qs-app://app/pdfjs/web/viewer.html")!

    let root: URL?

    init(root: URL?) {
        self.root = root?.standardizedFileURL.resolvingSymlinksInPath()
    }

    static func bundledWebRoot() -> URL? {
        Bundle.main.url(forResource: "WebContent", withExtension: nil)
    }

    /// True when the bundled web build is present (index + viewer).
    static func bundleAvailable() -> Bool {
        guard let root = bundledWebRoot() else { return false }
        return FileManager.default.fileExists(
            atPath: root.appendingPathComponent("pdfjs/web/viewer.html").path)
    }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else {
            task.didFailWithError(URLError(.badURL))
            return
        }
        let method = (task.request.httpMethod ?? "GET").uppercased()
        guard method == "GET" || method == "HEAD" else {
            respond(task, url: url, status: 405, mime: "text/plain", data: Data("Method not allowed".utf8))
            return
        }
        guard let file = Self.resolve(url: url, root: root),
              let data = try? Data(contentsOf: file, options: [.mappedIfSafe]) else {
            respond(task, url: url, status: 404, mime: "text/plain", data: Data("Not found".utf8))
            return
        }
        let mime = Self.mimeType(forExtension: file.pathExtension)
        respond(task, url: url, status: 200, mime: mime, data: method == "HEAD" ? Data() : data,
                length: data.count)
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {
        // Responses are sent synchronously in start.
    }

    /// Map qs-app://app/<path> to a file inside root, refusing traversal.
    static func resolve(url: URL, root: URL?) -> URL? {
        guard let root else { return nil }
        var path = url.path(percentEncoded: false)
        if path.isEmpty || path == "/" { path = "/index.html" }
        let parts = path.split(separator: "/").map(String.init)
        if parts.contains("..") || parts.contains(".") { return nil }
        var file = root
        for part in parts { file.appendPathComponent(part) }
        file = file.standardizedFileURL.resolvingSymlinksInPath()
        let rootPath = root.path.hasSuffix("/") ? root.path : root.path + "/"
        guard file.path.hasPrefix(rootPath) else { return nil }
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: file.path, isDirectory: &isDir) else { return nil }
        if isDir.boolValue {
            file.appendPathComponent("index.html")
            guard FileManager.default.fileExists(atPath: file.path) else { return nil }
        }
        return file
    }

    static func mimeType(forExtension ext: String) -> String {
        switch ext.lowercased() {
        case "html", "htm": return "text/html; charset=utf-8"
        case "js", "mjs": return "text/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "json", "ftl": return "application/json"
        case "wasm": return "application/wasm"
        case "svg": return "image/svg+xml"
        case "png": return "image/png"
        case "gif": return "image/gif"
        case "jpg", "jpeg": return "image/jpeg"
        case "pdf": return "application/pdf"
        case "zip", "whl": return "application/zip"
        case "ttf": return "font/ttf"
        case "pfb", "bcmap": return "application/octet-stream"
        case "md", "txt", "": return "text/plain; charset=utf-8"
        default: return "application/octet-stream"
        }
    }

    private func respond(_ task: WKURLSchemeTask, url: URL, status: Int, mime: String,
                         data: Data, length: Int? = nil) {
        let headers = [
            "Content-Type": mime,
            "Content-Length": String(length ?? data.count),
            "Cache-Control": "no-cache",
            "Access-Control-Allow-Origin": "*",
        ]
        guard let response = HTTPURLResponse(url: url, statusCode: status,
                                             httpVersion: "HTTP/1.1", headerFields: headers) else {
            task.didFailWithError(URLError(.cannotParseResponse))
            return
        }
        task.didReceive(response)
        if !data.isEmpty { task.didReceive(data) }
        task.didFinish()
    }
}
