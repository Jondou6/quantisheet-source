import UIKit
import XCTest
@testable import QuantiSheetiPad

final class BridgeTests: XCTestCase {
    func testSchemeResolvesFilesInsideRoot() throws {
        let root = FileManager.default.temporaryDirectory
            .appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(
            at: root.appendingPathComponent("pdfjs/web"), withIntermediateDirectories: true)
        let viewer = root.appendingPathComponent("pdfjs/web/viewer.html")
        try Data("<html></html>".utf8).write(to: viewer)

        let ok = BundledWebSchemeHandler.resolve(
            url: URL(string: "qs-app://app/pdfjs/web/viewer.html")!, root: root)
        XCTAssertEqual(ok?.standardizedFileURL.path, viewer.standardizedFileURL.path)

        let escape = BundledWebSchemeHandler.resolve(
            url: URL(string: "qs-app://app/../../etc/passwd")!, root: root)
        XCTAssertNil(escape)

        let missing = BundledWebSchemeHandler.resolve(
            url: URL(string: "qs-app://app/nope.js")!, root: root)
        XCTAssertNil(missing)
    }

    func testMimeTypes() {
        XCTAssertEqual(BundledWebSchemeHandler.mimeType(forExtension: "wasm"), "application/wasm")
        XCTAssertEqual(BundledWebSchemeHandler.mimeType(forExtension: "mjs"),
                       "text/javascript; charset=utf-8")
        XCTAssertEqual(BundledWebSchemeHandler.mimeType(forExtension: "whl"), "application/zip")
    }

    @MainActor
    func testPDFSniffAndSafeNames() {
        XCTAssertTrue(AppModel.looksLikePDF(Data("%PDF-1.7 ...".utf8)))
        XCTAssertTrue(AppModel.looksLikePDF(Data("junk%PDF-1.4".utf8)))
        XCTAssertFalse(AppModel.looksLikePDF(Data("PK\u{03}\u{04}".utf8)))
        XCTAssertEqual(AppModel.safeFileName("../../a:b.pdf"), "..-..-a-b.pdf")
        XCTAssertEqual(AppModel.safeFileName("  "), "QuantiSheet")
    }

    func testInfoPlistDeclaresPDFDocumentType() throws {
        let types = Bundle.main.object(forInfoDictionaryKey: "CFBundleDocumentTypes")
            as? [[String: Any]]
        // The unit-test bundle has its own Info.plist; read the app's instead.
        let appBundle = Bundle(for: AppModel.self)
        let appTypes = (appBundle.object(forInfoDictionaryKey: "CFBundleDocumentTypes")
            as? [[String: Any]]) ?? types ?? []
        let utis = appTypes.flatMap { ($0["LSItemContentTypes"] as? [String]) ?? [] }
        XCTAssertTrue(utis.contains("com.adobe.pdf"), "PDF document type missing: \(utis)")
        // An editor of PDFs, offered as a default opener (Files "Always Open With")
        let pdf = appTypes.first { (($0["LSItemContentTypes"] as? [String]) ?? []).contains("com.adobe.pdf") }
        XCTAssertEqual(pdf?["CFBundleTypeRole"] as? String, "Editor")
        XCTAssertEqual(pdf?["LSHandlerRank"] as? String, "Default")
    }

    func testInfoPlistSupportsIPhoneAndIPadOrientations() throws {
        let appBundle = Bundle(for: AppModel.self)
        // iOS resolves device-specific keys in infoDictionary, so
        // UISupportedInterfaceOrientations~ipad comes back empty on iPhone.
        // Read the raw Info.plist so both key sets are visible on either device.
        let raw = Self.rawInfoPlist(in: appBundle)

        let phone = (raw?["UISupportedInterfaceOrientations"] as? [String])
            ?? (appBundle.object(forInfoDictionaryKey: "UISupportedInterfaceOrientations") as? [String])
            ?? []
        XCTAssertTrue(phone.contains("UIInterfaceOrientationPortrait"),
                      "iPhone must allow portrait: \(phone)")

        if let pad = raw?["UISupportedInterfaceOrientations~ipad"] as? [String] {
            XCTAssertTrue(pad.contains("UIInterfaceOrientationPortrait"),
                          "iPad must allow portrait: \(pad)")
            XCTAssertTrue(pad.contains("UIInterfaceOrientationLandscapeLeft")
                          || pad.contains("UIInterfaceOrientationLandscapeRight"),
                          "iPad should allow landscape: \(pad)")
        } else if UIDevice.current.userInterfaceIdiom == .pad {
            let pad = appBundle.object(forInfoDictionaryKey: "UISupportedInterfaceOrientations~ipad") as? [String] ?? []
            XCTAssertTrue(pad.contains("UIInterfaceOrientationPortrait"),
                          "iPad must allow portrait: \(pad)")
            XCTAssertTrue(pad.contains("UIInterfaceOrientationLandscapeLeft")
                          || pad.contains("UIInterfaceOrientationLandscapeRight"),
                          "iPad should allow landscape: \(pad)")
        }
    }

    func testInfoPlistLaunchScreenUsesWebPageColor() throws {
        let appBundle = Bundle(for: AppModel.self)
        let launch = appBundle.object(forInfoDictionaryKey: "UILaunchScreen") as? [String: Any]
        XCTAssertEqual(launch?["UIColorName"] as? String, "LaunchBackground")
    }

    func testInfoPlistOpensPDFsOnAnyDevice() throws {
        let appBundle = Bundle(for: AppModel.self)
        let inPlace = appBundle.object(forInfoDictionaryKey: "LSSupportsOpeningDocumentsInPlace") as? Bool
        XCTAssertEqual(inPlace, true)
    }

    /// Parsed Info.plist on disk, including unsuffixed and ~ipad keys.
    private static func rawInfoPlist(in bundle: Bundle) -> [String: Any]? {
        let candidates = [
            bundle.url(forResource: "Info", withExtension: "plist"),
            bundle.bundleURL.appendingPathComponent("Info.plist"),
        ].compactMap { $0 }
        var seen = Set<URL>()
        for url in candidates {
            let standardized = url.standardizedFileURL
            if seen.contains(standardized) { continue }
            seen.insert(standardized)
            guard let data = try? Data(contentsOf: url),
                  let obj = try? PropertyListSerialization.propertyList(from: data, format: nil),
                  let dict = obj as? [String: Any]
            else { continue }
            return dict
        }
        return nil
    }
}
