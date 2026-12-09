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
        // iOS 26: tapping a PDF in Files opens Apple's Preview app, so go
        // the other way a person can: touch and hold, then the menu.
        let cell = files.cells.matching(NSPredicate(format: "label BEGINSWITH 'QS Share Probe'")).firstMatch
        // Files can take a while to notice a file put there from outside
        for _ in 0..<6 where !cell.waitForExistence(timeout: 8) {
            note("probe PDF not listed yet; reopening Files")
            files.terminate(); files.launch(); sleep(4)
            _ = tapFirst(files, ["Browse"], wait: 4); sleep(1)
            _ = tapFirst(files, ["On My iPhone", "On My iPad"], wait: 4); sleep(3)
        }
        XCTAssertTrue(cell.exists, "the probe PDF was not found in Files")
        guard cell.exists else { return }
        cell.press(forDuration: 1.3)
        sleep(2)
        shot("hold-menu")
        dump(files, "hold menu")
        let sb = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for name in ["Open With", "Open with", "Open In", "Get Info", "Quick Look", "Share"] {
            let hit = files.buttons[name].exists || files.staticTexts[name].exists
            note("hold menu has '\(name)': \(hit)")
        }
        // 1) "Open With", if this iOS offers it
        var handed = false
        if tapFirst(files, ["Open With"], wait: 2) {
            sleep(2)
            shot("open-with")
            dump(files, "open with")
            dump(sb, "open with (springboard)")
            let pick = files.descendants(matching: .any)
                .matching(NSPredicate(format: "label CONTAINS[c] 'QuantiSheet'")).firstMatch
            note("QuantiSheet under Open With: \(pick.exists)")
            if pick.exists { pick.tap(); sleep(5); handed = qs.state == .runningForeground }
            if !handed {   // close that menu and hold again for Share
                files.terminate(); files.launch(); sleep(3)
                _ = tapFirst(files, ["Browse"], wait: 4); sleep(1)
                _ = tapFirst(files, ["On My iPhone", "On My iPad"], wait: 4); sleep(2)
                cell.press(forDuration: 1.3); sleep(2)
            }
        }
        // 2) Share, then the row of apps
        if !handed {
            let share = files.buttons["Share"].exists ? files.buttons["Share"] : files.staticTexts["Share"]
            XCTAssertTrue(share.waitForExistence(timeout: 5), "no Share in the hold menu")
            share.tap()
            sleep(4)
            shot("share-sheet")
            dump(files, "share sheet")
            var inSheet = files.descendants(matching: .any)
                .matching(NSPredicate(format: "label CONTAINS[c] 'QuantiSheet'")).firstMatch
            var listed = inSheet.waitForExistence(timeout: 5)
            note("QuantiSheet in the share sheet's first screen: \(listed)")
            if !listed {
                // the end of the app row: More
                let row = files.collectionViews.cells.matching(NSPredicate(format: "label == 'More'")).firstMatch
                if row.exists { row.tap() } else {
                    files.swipeLeft()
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
