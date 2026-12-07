import Foundation
import SwiftUI
import UniformTypeIdentifiers

/// A file the web app asked to save (Save PDF, CSV, Excel, job...).
struct ExportedFile: Identifiable {
    let id = UUID()
    let url: URL
}

@MainActor
final class AppModel: ObservableObject {
    @Published var exported: ExportedFile?
    @Published var alertMessage: String?
    @Published var showImporter = false

    /// PDFs received before the web view finished loading.
    private(set) var pendingPDFs: [(name: String, data: Data)] = []
    weak var web: WebViewController?

    static let maxOpenBytes = 1_500 * 1024 * 1024

    func attach(_ controller: WebViewController) {
        web = controller
        flushPending()
    }

    func receive(_ url: URL) {
        guard url.isFileURL else { return }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }

        var data: Data?
        var readError: Error?
        // Coordinate the read so files from iCloud Drive / Mail are complete.
        let coordinator = NSFileCoordinator()
        var coordError: NSError?
        coordinator.coordinate(readingItemAt: url, options: [], error: &coordError) { readURL in
            do {
                data = try Data(contentsOf: readURL, options: [.mappedIfSafe])
            } catch {
                readError = error
            }
        }
        if let coordError { readError = coordError }

        guard let bytes = data else {
            alertMessage = "QuantiSheet couldn't read \(url.lastPathComponent)." +
                (readError.map { "\n\($0.localizedDescription)" } ?? "")
            return
        }
        guard bytes.count <= Self.maxOpenBytes else {
            alertMessage = "\(url.lastPathComponent) is too large to open on this device."
            return
        }
        guard Self.looksLikePDF(bytes) else {
            alertMessage = "\(url.lastPathComponent) isn't a PDF, so QuantiSheet can't open it."
            return
        }
        pendingPDFs.append((name: url.lastPathComponent, data: bytes))
        // "Open in place": the system may hand us the original. We only read it.
        flushPending()
    }

    func flushPending() {
        guard let web, web.isPageLoaded else { return }
        let items = pendingPDFs
        pendingPDFs.removeAll()
        for item in items {
            web.openPDF(name: item.name, data: item.data)
        }
    }

    static func looksLikePDF(_ data: Data) -> Bool {
        // The %PDF- header may be preceded by a few junk bytes.
        let head = data.prefix(1024)
        return head.range(of: Data("%PDF-".utf8)) != nil
    }

    // MARK: exports from the web app

    private var exports: [String: (name: String, data: Data)] = [:]

    func handleBridgeMessage(_ body: Any) {
        guard let dict = body as? [String: Any], let type = dict["type"] as? String else { return }
        switch type {
        case "ready":
            web?.isPageLoaded = true
            flushPending()
        case "opened":
            break
        case "pickPDF":
            // The web app's Open / Open a PDF: the Files picker (PDFs only)
            showImporter = true
        case "openError":
            let name = dict["name"] as? String ?? "The PDF"
            let message = dict["message"] as? String ?? ""
            alertMessage = "\(name) couldn't be opened. \(message)"
        case "exportBegin":
            if let id = dict["id"] as? String {
                exports[id] = (name: Self.safeFileName(dict["name"] as? String ?? "QuantiSheet"), data: Data())
            }
        case "exportChunk":
            if let id = dict["id"] as? String, let b64 = dict["data"] as? String,
               let chunk = Data(base64Encoded: b64), exports[id] != nil {
                exports[id]!.data.append(chunk)
            }
        case "exportEnd":
            if let id = dict["id"] as? String, let item = exports.removeValue(forKey: id) {
                saveExport(name: item.name, data: item.data)
            }
        case "log":
            #if DEBUG
            print("[web]", dict["message"] as? String ?? "")
            #endif
        default:
            break
        }
    }

    private func saveExport(name: String, data: Data) {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("Exports", isDirectory: true)
            .appendingPathComponent(UUID().uuidString, isDirectory: true)
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let url = dir.appendingPathComponent(name)
            try data.write(to: url, options: .atomic)
            exported = ExportedFile(url: url)
        } catch {
            alertMessage = "The file couldn't be saved. \(error.localizedDescription)"
        }
    }

    static func safeFileName(_ raw: String) -> String {
        var name = raw.replacingOccurrences(of: "/", with: "-")
            .replacingOccurrences(of: ":", with: "-")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if name.isEmpty || name == "." || name == ".." { name = "QuantiSheet" }
        return name
    }
}
