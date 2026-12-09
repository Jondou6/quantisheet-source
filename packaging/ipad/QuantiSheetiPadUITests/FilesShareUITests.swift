import XCTest

/// The real path a person takes (Jon, Dec 9: "when I tried in the iphone I
/// could not do it"): a PDF in the Files app, previewed, then handed to
/// QuantiSheet from the share sheet. Run with ios-sim-verify mode=share,
/// which puts "QS Share Probe.pdf" in On My iPhone first. Logs everything
/// it sees ("[share] ...") so a failure shows where the path breaks.
final class FilesShareUITests: XCTestCase {
    private let files = XCUIApplication(bundleIdentifier: "com.apple.DocumentsApp")
    private let qs = XCUIApplication()
    private var step = 0

    private func note(_ s: String) { print("[share] \(s)") }

    private func shot(_ label: String) {
        step += 1
        let a = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        a.name = String(format: "share-%02d-%@", step, label)
        a.lifetime = .keepAlways
        add(a)
    }

    private func dump(_ app: XCUIApplication, _ place: String) {
        guard let snap = try? app.snapshot() else { note("\(place): no snapshot"); return }
        var out: [String] = []
        func walk(_ e: XCUIElementSnapshot) {
            let t = e.elementType
            if [.button, .cell, .staticText, .link, .tab, .menuItem, .collectionView].contains(t),
               !(e.label.isEmpty && e.identifier.isEmpty) {
                out.append("\(t.rawValue):'\(e.label)'#\(e.identifier)")
            }
            e.children.forEach(walk)
        }
        walk(snap)
        note("\(place): \(out.prefix(90).joined(separator: " | "))")
    }

    private func tapFirst(_ app: XCUIApplication, _ labels: [String], wait: TimeInterval = 6) -> Bool {
        for l in labels {
            let p = NSPredicate(format: "label ==[c] %@ OR label BEGINSWITH[c] %@", l, l)
            for q in [app.buttons, app.cells, app.staticTexts, app.tabBars.buttons, app.links] {
                let e = q.matching(p).firstMatch
                if e.waitForExistence(timeout: wait) && e.isHittable { e.tap(); note("tapped '\(l)'"); return true }
            }
        }
        note("none of \(labels) found")
        return false
    }

    func testOpenPDFFromFilesShareSheet() throws {
        continueAfterFailure = true
        // make sure QuantiSheet is installed and registered, then leave it
        qs.launch()
        XCTAssertTrue(qs.webViews["qsWebView"].waitForExistence(timeout: 40))
        qs.terminate()

        files.launch()
        sleep(4)
        shot("files-start")
        dump(files, "files start")
        _ = tapFirst(files, ["Browse"], wait: 4)
        sleep(1)
        _ = tapFirst(files, ["On My iPhone", "On My iPad"], wait: 4)
        sleep(2)
        shot("files-on-my-iphone")
        dump(files, "on my iphone")
        let opened = tapFirst(files, ["QS Share Probe"], wait: 8)
        XCTAssertTrue(opened, "the probe PDF was not found in Files")
        sleep(4)
        shot("after-tapping-pdf")
        // Did it open straight in QuantiSheet (default handler) or in a preview?
        let straight = qs.state == .runningForeground
        note("after tapping the PDF in Files: QuantiSheet in front = \(straight)")
        if !straight {
            dump(files, "preview")
            let openIn = files.buttons.matching(NSPredicate(format: "label BEGINSWITH[c] 'Open in'")).firstMatch
            note("preview 'Open in' button: \(openIn.exists ? openIn.label : "none")")
            XCTAssertTrue(tapFirst(files, ["Share"], wait: 6), "no Share button in the preview")
            sleep(3)
            shot("share-sheet")
            dump(files, "share sheet")
            let inSheet = files.descendants(matching: .any)
                .matching(NSPredicate(format: "label CONTAINS[c] 'QuantiSheet'")).firstMatch
            let listed = inSheet.waitForExistence(timeout: 5)
            note("QuantiSheet in the share sheet: \(listed)")
            XCTAssertTrue(listed, "QuantiSheet is not in the share sheet for a PDF")
            if listed { inSheet.tap(); sleep(5) }
        }
        shot("after-share")
        let front = qs.wait(for: .runningForeground, timeout: 15)
        note("QuantiSheet in front after the hand-off: \(front)")
        XCTAssertTrue(front, "QuantiSheet did not come to the front")
        let web = qs.webViews["qsWebView"]
        XCTAssertTrue(web.waitForExistence(timeout: 30))
        let welcomeGone = web.buttons["Open a PDF"].waitForNonExistence(timeout: 45)
        sleep(3)
        shot("quantisheet-with-pdf")
        note("PDF open in QuantiSheet (welcome gone): \(welcomeGone)")
        XCTAssertTrue(welcomeGone, "QuantiSheet came up but the PDF did not open")
    }
}
