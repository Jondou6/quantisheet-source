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

    /// Files > On My iPhone > touch and hold the probe PDF. False if not found.
    private func holdProbe(warm: Bool = false) -> Bool {
        continueAfterFailure = true
        // make sure QuantiSheet is installed and registered, then leave it
        qs.launch()
        XCTAssertTrue(qs.webViews["qsWebView"].waitForExistence(timeout: 40))
        if warm {
            // leave QuantiSheet running in the background, as on a phone
            // where it was used earlier
            sleep(8); XCUIDevice.shared.press(.home); sleep(3)
        } else {
            qs.terminate()
        }
        files.terminate()
        files.activate()
        sleep(5)
        _ = tapFirst(files, ["Browse"], wait: 4)
        sleep(1)
        _ = tapFirst(files, ["On My iPhone", "On My iPad"], wait: 4)
        sleep(2)
        let cell = files.cells.matching(NSPredicate(format: "label BEGINSWITH 'QS Share Probe'")).firstMatch
        for _ in 0..<4 where !cell.waitForExistence(timeout: 8) {
            note("probe PDF not listed yet; reopening Files")
            _ = tapFirst(files, ["Browse"], wait: 4); sleep(2)
            _ = tapFirst(files, ["On My iPhone", "On My iPad"], wait: 4); sleep(5)
        }
        XCTAssertTrue(cell.exists, "the probe PDF was not found in Files")
        guard cell.exists else { return false }
        cell.press(forDuration: 1.3)
        sleep(2)
        shot("hold-menu")
        return true
    }

    /// Tap by screen position, so XCTest does not wait for Files to go idle
    /// while iOS is switching apps (that wait hung the fifth run).
    private func tapAt(_ e: XCUIElement) {
        let f = e.frame
        note("tap at \(Int(f.midX)),\(Int(f.midY))")
        XCUIApplication(bundleIdentifier: "com.apple.springboard")
            .coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: f.midX, dy: f.midY)).tap()
    }

    private func checkPDFOpened(_ how: String) {
        sleep(6)
        shot("after-\(how)")
        let front = qs.wait(for: .runningForeground, timeout: 20)
        note("\(how): QuantiSheet in front after the hand-off: \(front)")
        XCTAssertTrue(front, "QuantiSheet did not come to the front")
        guard front else { return }
        let web = qs.webViews["qsWebView"]
        XCTAssertTrue(web.waitForExistence(timeout: 30))
        let welcomeGone = web.buttons["Open a PDF"].waitForNonExistence(timeout: 45)
        sleep(3)
        shot("quantisheet-with-pdf-\(how)")
        note("\(how): PDF open in QuantiSheet (welcome gone): \(welcomeGone)")
        XCTAssertTrue(welcomeGone, "QuantiSheet came up but the PDF did not open")
    }

    func test1OpenWith() throws {
        guard holdProbe() else { return }
        XCTAssertTrue(tapFirst(files, ["Open With"], wait: 3), "no Open With in the hold menu")
        sleep(2)
        shot("open-with")
        let pick = files.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS[c] 'QuantiSheet'")).firstMatch
        let there = pick.waitForExistence(timeout: 5)
        note("QuantiSheet under Open With: \(there)")
        XCTAssertTrue(there, "QuantiSheet is not under Open With")
        guard there else { return }
        tapAt(pick)
        checkPDFOpened("open-with")
    }

    func test2ShareSheet() throws { try shareSheet(warm: false) }
    /// QuantiSheet already running in the background (not started fresh)
    func test3ShareSheetWarm() throws { try shareSheet(warm: true) }

    private func shareSheet(warm: Bool) throws {
        guard holdProbe(warm: warm) else { return }
        XCTAssertTrue(tapFirst(files, ["Share"], wait: 3), "no Share in the hold menu")
        sleep(5)
        shot("share-sheet")
        dump(files, "share sheet")
        var inSheet = files.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS[c] 'QuantiSheet'")).firstMatch
        var listed = inSheet.waitForExistence(timeout: 5)
        note("QuantiSheet in the share sheet's first screen: \(listed)")
        if !listed {
            // the end of the app row: More
            let row = files.cells.matching(NSPredicate(format: "label == 'More'")).firstMatch
            note("More cell in the app row: \(row.exists)")
            if row.exists {
                if !row.isHittable { files.collectionViews.firstMatch.swipeLeft(); sleep(1) }
                shot("share-row-end")
                tapAt(row)
            } else {
                _ = tapFirst(files, ["More"], wait: 3)
            }
            sleep(3)
            shot("share-more")
            dump(files, "share More list")
            inSheet = files.descendants(matching: .any)
                .matching(NSPredicate(format: "label CONTAINS[c] 'QuantiSheet'")).firstMatch
            listed = inSheet.waitForExistence(timeout: 4)
            note("QuantiSheet under More: \(listed)")
        }
        XCTAssertTrue(listed, "QuantiSheet is not offered in the share sheet for a PDF")
        guard listed else { return }
        tapAt(inSheet)
        checkPDFOpened("share")
    }
}
