import Foundation
import SwiftUI
import UIKit
import UniformTypeIdentifiers
#if DEBUG
import PDFKit
import CryptoKit
#endif

/// A file the web app asked to save (Save PDF, CSV, Excel, job...).
struct ExportedFile: Identifiable {
    let id = UUID()
    let url: URL
}

/// The PDF iOS handed to QuantiSheet. Opened in place (Files "Always Open
/// With", Open in from an app that shares the original), Save PDF writes
/// over it, as Save does on Windows. Handed over as a copy (most Mail and
/// AirDrop paths put a copy in Documents/Inbox), the original can't be
/// reached, so Save PDF says so and offers Save to Files.
struct OpenedFile {
    let name: String
    let url: URL
    let inPlace: Bool
    let bookmark: Data?
}

/// What Save PDF did, shown in a box with a "Share a Copy" choice.
struct SaveNotice: Identifiable {
    let id = UUID()
    let title: String
    let message: String
    let copy: URL          // a copy of what was saved, for Share / Save to Files
    let offerLabel: String
}

@MainActor
final class AppModel: ObservableObject {
    @Published var exported: ExportedFile?
    @Published var alertMessage: String?
    @Published var showImporter = false
    @Published var saveNotice: SaveNotice?
    @Published var showAbout = false

    /// The PDF iOS handed over most recently (nil after the web app opens
    /// another PDF by itself, e.g. from Recent jobs).
    private(set) var current: OpenedFile?

    /// PDFs received before the web view finished loading.
    private(set) var pendingPDFs: [(name: String, data: Data)] = []
    weak var web: WebViewController?

    /// What happened to the last few PDFs iOS handed over. Shown in About,
    /// kept only in memory on this device, so a tester can screenshot it.
    @Published private(set) var handoffLog: [String] = []
    func logHandoff(_ line: String) {
        let f = DateFormatter(); f.dateFormat = "HH:mm:ss"
        handoffLog.append("\(f.string(from: Date())) \(line)")
        if handoffLog.count > 30 { handoffLog.removeFirst(handoffLog.count - 30) }
    }

    static let maxOpenBytes = 1_500 * 1024 * 1024

    func attach(_ controller: WebViewController) {
        web = controller
        flushPending()
    }

    /// inPlace nil: decided by where the file is. A file inside the app's
    /// own container (Documents/Inbox, tmp) is a copy; anywhere else (another
    /// app's folder, iCloud Drive, a file provider) is the original.
    func receive(_ url: URL, inPlace: Bool? = nil) {
        guard url.isFileURL else { logHandoff("got a link that is not a file: \(url.scheme ?? "?")"); return }
        let scoped = url.startAccessingSecurityScopedResource()
        logHandoff("iOS handed over \(url.lastPathComponent) (in app's own folder: \(Self.isInsideAppContainer(url)), access granted: \(scoped))")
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

        logHandoff("read \(data?.count ?? -1) bytes" + (readError.map { ", error: \($0.localizedDescription)" } ?? ""))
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
        let original = inPlace ?? !Self.isInsideAppContainer(url)
        let bookmark = original ? (try? url.bookmarkData(options: [], includingResourceValuesForKeys: nil,
                                                          relativeTo: nil)) : nil
        current = OpenedFile(name: url.lastPathComponent, url: url, inPlace: original, bookmark: bookmark)
        #if DEBUG
        Self.debugOpenedHash = Self.digest(bytes)
        #endif
        pendingPDFs.append((name: url.lastPathComponent, data: bytes))
        // "Open in place": the system may hand us the original. We only read it.
        flushPending()
    }

    func flushPending() {
        guard let web, web.isPageLoaded else {
            if !pendingPDFs.isEmpty { logHandoff("waiting for the page to finish loading") }
            return
        }
        let items = pendingPDFs
        pendingPDFs.removeAll()
        for item in items {
            web.openPDF(name: item.name, data: item.data)
        }
    }

    static func isInsideAppContainer(_ url: URL) -> Bool {
        func real(_ path: String) -> String {
            URL(fileURLWithPath: path).standardizedFileURL.resolvingSymlinksInPath().path
        }
        let home = real(NSHomeDirectory())
        let path = real(url.path)
        return path == home || path.hasPrefix(home + "/")
    }

    static func looksLikePDF(_ data: Data) -> Bool {
        // The %PDF- header may be preceded by a few junk bytes.
        let head = data.prefix(1024)
        return head.range(of: Data("%PDF-".utf8)) != nil
    }

    // MARK: exports from the web app

    private var exports: [String: (name: String, data: Data, print: Bool)] = [:]

    func handleBridgeMessage(_ body: Any) {
        guard let dict = body as? [String: Any], let type = dict["type"] as? String else { return }
        switch type {
        case "ready":
            web?.isPageLoaded = true
            flushPending()
        case "opened":
            logHandoff("page says opened: \(dict["name"] as? String ?? "?")")
        case "foreignDoc":
            // the web app opened a PDF by itself: Save PDF no longer means
            // the file iOS handed over
            current = nil
        case "about":
            // the web page's "Source code (AGPL-3.0)" link inside the app
            showAbout = true
        case "pickPDF":
            // The web app's Open / Open a PDF: the Files picker (PDFs only)
            showImporter = true
        case "openError":
            let name = dict["name"] as? String ?? "The PDF"
            let message = dict["message"] as? String ?? ""
            logHandoff("page says open error: \(message)")
            alertMessage = "\(name) couldn't be opened. \(message)"
        case "exportBegin":
            if let id = dict["id"] as? String {
                // print: the web app's Print made a print-ready PDF (sharp
                // lines) for the system print screen (AirPrint)
                exports[id] = (name: Self.safeFileName(dict["name"] as? String ?? "QuantiSheet"), data: Data(),
                               print: dict["print"] as? Bool ?? false)
            }
        case "exportChunk":
            if let id = dict["id"] as? String, let b64 = dict["data"] as? String,
               let chunk = Data(base64Encoded: b64), exports[id] != nil {
                exports[id]!.data.append(chunk)
            }
        case "exportEnd":
            if let id = dict["id"] as? String, let item = exports.removeValue(forKey: id) {
                if item.print && Self.looksLikePDF(item.data) {
                    printPDF(name: item.name, data: item.data)
                } else {
                    saveExport(name: item.name, data: item.data)
                }
            }
        case "log":
            #if DEBUG
            print("[web]", dict["message"] as? String ?? "")
            #endif
        default:
            break
        }
    }

    /// Print: the print-ready PDF the web app made (Jan 1, 2027: the
    /// drawing as lines, at the size and scale chosen in Print Preview)
    /// goes to iOS's own print screen. Without a printer service the share
    /// sheet opens instead (Save to Files, AirDrop, Print...).
    private func printPDF(name: String, data: Data) {
        guard UIPrintInteractionController.isPrintingAvailable,
              UIPrintInteractionController.canPrint(data) else {
            if let url = writeTemp(name: name, data: data) { exported = ExportedFile(url: url) }
            return
        }
        let info = UIPrintInfo(dictionary: nil)
        info.outputType = .general
        info.jobName = (name as NSString).deletingPathExtension
        let pic = UIPrintInteractionController.shared
        pic.printInfo = info
        pic.printingItem = data
        pic.present(animated: true) { [weak self] _, _, error in
            guard let error else { return }
            Task { @MainActor in
                self?.alertMessage = "Printing didn't start. \(error.localizedDescription)"
            }
        }
    }

    private func saveExport(name: String, data: Data) {
        // Save PDF of the file iOS handed over: the web app names the
        // download after the open file. Other downloads (CSV, Excel, job,
        // reports) keep going to the share sheet.
        if let cur = current, name == cur.name, Self.looksLikePDF(data) {
            saveOriginal(cur, data: data)
            return
        }
        guard let url = writeTemp(name: name, data: data) else { return }
        exported = ExportedFile(url: url)
    }

    private func writeTemp(name: String, data: Data) -> URL? {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("Exports", isDirectory: true)
            .appendingPathComponent(UUID().uuidString, isDirectory: true)
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let url = dir.appendingPathComponent(name)
            try data.write(to: url, options: .atomic)
            return url
        } catch {
            alertMessage = "The file couldn't be saved. \(error.localizedDescription)"
            return nil
        }
    }

    /// Write Save PDF's bytes over the original (a coordinated write, inside
    /// the security scope iOS gave with the file), or say why not.
    private func saveOriginal(_ cur: OpenedFile, data: Data) {
        guard let copy = writeTemp(name: cur.name, data: data) else { return }
        guard cur.inPlace else {
            saveNotice = SaveNotice(
                title: "Saved as a copy",
                message: "\(cur.name) came to QuantiSheet as a copy (from Mail or AirDrop), " +
                    "so the original can't be changed. Save it to Files or send it on instead.",
                copy: copy, offerLabel: "Save to Files…")
            return
        }
        var url = cur.url
        if let bm = cur.bookmark {
            var stale = false
            if let resolved = try? URL(resolvingBookmarkData: bm, options: [], relativeTo: nil,
                                       bookmarkDataIsStale: &stale) {
                url = resolved
            }
        }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        var coordError: NSError?
        var writeError: Error?
        NSFileCoordinator().coordinate(writingItemAt: url, options: .forReplacing, error: &coordError) { target in
            do {
                // Not .atomic: the grant covers the file, not its folder,
                // so a temporary file beside it may be refused.
                try data.write(to: target)
            } catch {
                writeError = error
            }
        }
        if let err = writeError ?? coordError {
            saveNotice = SaveNotice(
                title: "Couldn't save over \(cur.name)",
                message: "\(err.localizedDescription)\nSave it to Files or send it on instead.",
                copy: copy, offerLabel: "Save to Files…")
            return
        }
        var message = "Your changes are in \(cur.name)."
        #if DEBUG
        message += " " + Self.debugCheck(url)
        #endif
        saveNotice = SaveNotice(title: "Saved", message: message, copy: copy, offerLabel: "Share a Copy…")
    }

    #if DEBUG
    static var debugOpenedHash = ""
    static func digest(_ d: Data) -> String { SHA256.hash(data: d).description }

    /// For the simulator test: what the original file holds now.
    static func debugCheck(_ url: URL) -> String {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        let data = (try? Data(contentsOf: url)) ?? Data()
        let text = PDFDocument(url: url)?.string ?? ""
        let probe = ProcessInfo.processInfo.environment["QS_SAVE_PROBE"] ?? "QSPROBE"
        return "[check: \(data.count) bytes, changed=\(digest(data) != debugOpenedHash), " +
            "pdf=\(looksLikePDF(data)), " +
            "text has \(probe)=\(text.contains(probe))]"
    }
    #endif

    static func safeFileName(_ raw: String) -> String {
        var name = raw.replacingOccurrences(of: "/", with: "-")
            .replacingOccurrences(of: ":", with: "-")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if name.isEmpty || name == "." || name == ".." { name = "QuantiSheet" }
        return name
    }
}
