import UIKit
import XCTest

/// Real finger taps (XCUITest synthesizes touches) on the QuantiSheet start
/// screen and on an open PDF, with a screenshot after every step. CI
/// (ios-sim-verify.yml) exports the screenshots and the text report.
/// Debug builds only: -QSTapProbe shows a red "TAP PROBE taps N last X"
/// label that counts clicks the web page received.
final class TouchUITests: XCTestCase {
    private var app: XCUIApplication!
    private var report: [String] = []
    private var step = 0

    override func setUpWithError() throws {
        continueAfterFailure = true
    }

    override func tearDownWithError() throws {
        let a = XCTAttachment(string: report.joined(separator: "\n"))
        a.name = "report-\(name)"
        a.lifetime = .keepAlways
        add(a)
        app?.terminate()
    }

    private func note(_ s: String) {
        report.append(s)
        print("[touch] \(s)")
    }

    private func shot(_ label: String) {
        step += 1
        let a = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        a.name = String(format: "%02d-%@", step, label)
        a.lifetime = .keepAlways
        add(a)
    }

    private var web: XCUIElement { app.webViews["qsWebView"] }

    private func probe() -> String {
        let q = web.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'TAP PROBE'")).firstMatch
        return q.exists ? q.label : "(no tap probe label)"
    }

    private func launch(_ extra: [String] = [], env: [String: String] = [:]) {
        app = XCUIApplication()
        app.launchArguments = ["-QSTapProbe"] + extra
        app.launchEnvironment = env
        app.launch()
        XCTAssertTrue(web.waitForExistence(timeout: 30), "web view did not appear")
    }

    /// A web button by its visible text (first match that is on screen).
    /// (Web buttons with a title= expose "Text title..." or the title as
    /// their label, so a label that starts with the text also counts.)
    /// A button with aria-pressed (the web app's Edit) is a toggle to
    /// XCUITest, not a button: run B (Dec 7) reported "MISSING button
    /// 'Edit'" on all three devices because only buttons were searched.
    private func button(_ label: String) -> XCUIElement {
        let queries = [web.buttons, web.descendants(matching: .toggle)]
        for q in queries {
            let exact = q.matching(NSPredicate(format: "label == %@", label)).firstMatch
            if exact.exists { return exact }
        }
        for q in queries {
            let near = q.matching(NSPredicate(format: "label BEGINSWITH %@", label + " ")).firstMatch
            if near.exists { return near }
        }
        // any other element type with that label (run C, Dec 7: the
        // web app's Edit was on screen but neither a button nor a toggle)
        let notText = XCUIElement.ElementType.staticText.rawValue
        let any = web.descendants(matching: .any).matching(NSPredicate(
            format: "(label == %@ OR label BEGINSWITH %@) AND elementType != %d",
            label, label + " ", notText)).firstMatch
        if any.exists { return any }
        return web.buttons.matching(NSPredicate(format: "label == %@", label)).firstMatch
    }

    /// button(label), polled once a second. iOS 27 (Xcode 27 runs 50367904192
    /// and 50377116238): right after a PDF opens the web view's tree can be
    /// empty for 10 s or more, and a toggle (Edit) never matches a plain
    /// waitForExistence on the buttons-only fallback query.
    private func findButton(_ label: String, timeout: TimeInterval) -> XCUIElement {
        let end = Date().addingTimeInterval(timeout)
        var b = button(label)
        while !b.exists && Date() < end {
            sleep(1)
            b = button(label)
        }
        return b
    }

    /// What XCUITest sees along the bottom of the screen, for a MISSING button.
    private func dumpBottom() {
        // one snapshot of the tree (element queries go stale while the page
        // changes: run 47885377378 failed here on "Element at index 48")
        guard let root = try? web.snapshot() else { note("bottom of screen: (no snapshot)"); return }
        let limit = screenFrame.maxY - 140
        var seen: [String] = []
        var stack: [XCUIElementSnapshot] = [root]
        while let e = stack.popLast(), seen.count < 60 {
            stack.append(contentsOf: e.children)
            let f = e.frame
            if f.isEmpty || f.minY < limit || f.height > 140 { continue }
            seen.append("type=\(e.elementType.rawValue) label='\(e.label.prefix(30))' id='\(e.identifier)' \(Int(f.minX)),\(Int(f.minY)) \(Int(f.width))x\(Int(f.height))")
        }
        note("bottom of screen: " + seen.joined(separator: " | "))
    }

    /// Edit is on: iPhone shows the edit bar's Done, iPad the edit row's Select.
    private var isPhone: Bool { UIDevice.current.userInterfaceIdiom == .phone }

    /// iPhone: the edit bar's Done (or Select) means Edit is on. iPad: the
    /// Takeoff panel has a Done of its own (w6p run, Dec 8: the test tapped
    /// it, then turned Edit off by mistake), so only Select or the Edit
    /// toggle's value count there.
    private func editIsOn() -> Bool {
        // iOS 27: an empty tree right after a PDF opens read as "Edit off",
        // and the test then tapped Edit off (run 50385827679, test6)
        for _ in 0..<20 where !(button("Edit").exists || button("Select").exists || button("Done").exists) {
            sleep(1)
        }
        if button("Select").exists { return true }
        if isPhone && button("Done").exists { return true }
        let e = button("Edit")
        return e.exists && "\(e.value ?? "")" == "1"
    }

    private var screenFrame: CGRect { app.windows.firstMatch.frame }

    /// Fully on screen and tappable (not scrolled away, not covered).
    @discardableResult
    private func onScreen(_ label: String) -> Bool {
        let b = findButton(label, timeout: 20)
        guard b.exists else { note("on screen? '\(label)': MISSING"); return false }
        let f = b.frame
        let inside = screenFrame.insetBy(dx: -0.5, dy: -0.5).contains(f)
        let ok = inside && b.isHittable && f.width >= 43.5 && f.height >= 43.5
        note("on screen? '\(label)' frame=\(Int(f.minX)),\(Int(f.minY)) \(Int(f.width))x\(Int(f.height)) inside=\(inside) hittable=\(b.isHittable) -> \(ok ? "OK" : "NOT OK")")
        return ok
    }

    /// Every web button and toggle that is on screen is at least 44 x 44 pt
    /// (Apple's minimum). Ones scrolled out of view are skipped here; the
    /// tools that must be in view are checked by name with onScreen().
    private func checkTouchTargets(_ place: String) {
        let screen = screenFrame
        var bad: [String] = []
        var count = 0
        // iOS 27: the tree can be empty for a few seconds after a PDF opens
        // ("0 on screen" in run 50321574903), so retry before checking nothing
        // read from one snapshot: element queries go stale while the page
        // changes (Xcode 27 run 50350746885: "No matches found for Element
        // at index 31")
        for attempt in 0..<10 {
            bad = []; count = 0
            var stack: [XCUIElementSnapshot] = []
            if let root = try? web.snapshot() { stack.append(root) }
            while let e = stack.popLast() {
                stack.append(contentsOf: e.children)
                guard e.elementType == .button || e.elementType == .toggle else { continue }
                let f = e.frame
                if f.isEmpty || !screen.contains(f) { continue }
                count += 1
                if f.width < 43.5 || f.height < 43.5 {
                    bad.append("'\(e.label.prefix(24))' \(Int(f.width))x\(Int(f.height)) at \(Int(f.minX)),\(Int(f.minY))")
                }
            }
            if count > 0 || attempt == 9 { break }
            sleep(1)
        }
        note("touch targets [\(place)]: \(count) on screen, " +
             (bad.isEmpty ? "all 44 pt or more" : "\(bad.count) under 44 pt: " + bad.joined(separator: "; ")))
        XCTAssertTrue(bad.isEmpty, "buttons under 44 pt on \(place): \(bad.joined(separator: "; "))")
    }

    /// Tap like a finger: at the centre of the element's frame on screen.
    @discardableResult
    private func fingerTap(_ label: String, wait: TimeInterval = 20, settle: UInt32 = 2) -> Bool {
        let b = findButton(label, timeout: wait)
        guard b.exists else {
            note("MISSING button '\(label)'")
            dumpBottom()
            return false
        }
        let f = b.frame
        let wf = web.frame
        let topInset = app.windows.firstMatch.frame.minY
        note("button '\(label)' frame=\(Int(f.minX)),\(Int(f.minY)) \(Int(f.width))x\(Int(f.height)) web=\(Int(wf.minY))..\(Int(wf.maxY)) hittable=\(b.isHittable) top=\(Int(topInset))")
        let before = probe()
        app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: f.midX, dy: f.midY)).tap()
        sleep(settle)
        let after = probe()
        // only clicks count; the part after " | " (touches) is for the log
        func clicks(_ s: String) -> Substring { s.split(separator: "|").first ?? Substring(s) }
        var got = clicks(after) != clicks(before)
        // Right after a PDF opens (or the Files picker closes) WebKit can
        // drop the click of a touch that did reach the page (w6p run, Dec 8:
        // "down 1 on qsTakeoffBtn", no click, on the 13-inch iPad only).
        // Log it plainly and tap once more, as a person would.
        if !got && after != before {
            note("tap '\(label)': the touch reached the page but no click came (page busy?); tapping once more")
            sleep(2)
            let again = probe()
            app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: b.frame.midX, dy: b.frame.midY)).tap()
            sleep(settle)
            got = clicks(probe()) != clicks(again)
        }
        note("tap '\(label)': probe before='\(before)' after='\(after)' -> \(got ? "WEB GOT THE TAP" : "NO CLICK REACHED THE WEB PAGE")")
        return got
    }

    /// The Files picker (or WebKit's file menu) is on screen. iOS 27 dropped
    /// the picker's "Cancel" button (runs 50321574903 and 50327788185 waited
    /// for it in vain), so any of its usual parts counts, polled once a second.
    private func filePickerShown(timeout: TimeInterval) -> Bool {
        let end = Date().addingTimeInterval(timeout)
        repeat {
            for name in ["Cancel", "Close", "Browse", "Choose File", "Done"] where app.buttons[name].firstMatch.exists {
                note("file picker: found button '\(name)'"); return true
            }
            if app.navigationBars.firstMatch.exists {
                note("file picker: found navigation bar '\(app.navigationBars.firstMatch.identifier)'"); return true
            }
            if app.staticTexts["Recents"].firstMatch.exists { note("file picker: found Recents"); return true }
            if app.sheets.firstMatch.exists || app.menuItems["Choose File"].firstMatch.exists {
                note("file picker: found a sheet or file menu"); return true
            }
            sleep(1)
        } while Date() < end
        return false
    }

    private func dismissPickerIfAny() {
        // The Files picker (UIDocumentPicker) or WebKit's file menu
        for name in ["Cancel", "Close", "Done"] {
            let b = app.buttons[name].firstMatch
            if b.exists && b.isHittable { b.tap(); sleep(1); return }
        }
        // iOS 27's picker has no Cancel: use its navigation bar's own close
        // button (the first one), else swipe the sheet down
        let bar = app.navigationBars.firstMatch
        if bar.exists {
            let close = bar.buttons.firstMatch
            if close.exists && close.isHittable { note("closing picker with '\(close.label)'"); close.tap(); sleep(1) }
            else { bar.swipeDown(velocity: .fast); sleep(1) }
        }
    }

    /// Web builds from w6c open a PDF with Edit on; on iPhone (w6j) the edit
    /// bar then replaces the bottom row, so Takeoff is hidden until Done.
    private func leaveEditIfOn() {
        if editIsOn() && (button("Done").exists || !button("Takeoff").isHittable) {
            note("Edit was on after opening; leaving it")
            fingerTap(isPhone && button("Done").exists ? "Done" : "Edit")
        }
    }

    /// Build 6's layout (Debug-only -QSLegacyLayout), for the "before" shots.
    func test0LegacyLayoutBefore() throws {
        launch(["-QSLegacyLayout"])
        XCTAssertTrue(button("Open a PDF").waitForExistence(timeout: 45), "start screen did not appear")
        sleep(3)
        shot("BEFORE-build6-layout-start")
        for label in ["Takeoff", "Open", "Service tools"] {
            if button(label).exists {
                fingerTap(label)
                shot("BEFORE-after-tap-\(label.lowercased().replacingOccurrences(of: " ", with: "-"))")
            }
        }
    }

    func test1StartScreen() throws {
        launch()
        let open = button("Open a PDF")
        XCTAssertTrue(open.waitForExistence(timeout: 45), "start screen did not appear")
        sleep(3)
        note("device: \(UIDevice.current.name) screen=\(XCUIScreen.main.screenshot().image.size)")
        shot("start-screen")
        checkTouchTargets("start screen")

        // web 1.1.62-w7t/w7v: Dec 1 to Jan 6 the start screen says "Merry
        // Christmas" (the hat worn by its "M", w7v) and "Jesus is the Reason For The
        // Season", on screen and clear of the status bar
        let cal = Calendar.current, today = Date()
        let month = cal.component(.month, from: today), day = cal.component(.day, from: today)
        if month == 12 || (month == 1 && day <= 6) {
            let merry = app.staticTexts["Merry Christmas"].firstMatch
            let reason = app.staticTexts["Jesus is the Reason For The Season"].firstMatch
            XCTAssertTrue(merry.waitForExistence(timeout: 10), "no Merry Christmas on the start screen")
            XCTAssertTrue(reason.exists, "no Jesus is the Reason For The Season line")
            let screen = app.windows.firstMatch.frame
            note("christmas: merry=\(merry.frame) reason=\(reason.frame) screen=\(screen)")
            XCTAssertGreaterThan(merry.frame.minY, 50, "Merry Christmas is under the status bar")
            XCTAssertLessThanOrEqual(merry.frame.maxX, screen.maxX, "Merry Christmas runs off the screen")
            XCTAssertLessThanOrEqual(reason.frame.maxX, screen.maxX, "the second line runs off the screen")
        }

        XCTAssertTrue(fingerTap("Service tools"), "tap on Service tools did not reach the page")
        shot("after-tap-service-tools")

        // web 1.1.62-w6v and later: Calculators beside Service tools opens with no PDF
        app.terminate(); launch()
        XCTAssertTrue(button("Open a PDF").waitForExistence(timeout: 45))
        sleep(2)
        XCTAssertTrue(fingerTap("Calculators"), "tap on Calculators did not reach the page")
        shot("after-tap-calculators")

        app.terminate(); launch()
        XCTAssertTrue(button("Open a PDF").waitForExistence(timeout: 45))
        sleep(2)
        XCTAssertTrue(fingerTap("Open a PDF", settle: 3), "tap on Open a PDF did not reach the page")
        let picker = filePickerShown(timeout: 20)
        note("file picker shown after Open a PDF: \(picker)")
        shot("after-tap-open-a-pdf")
        XCTAssertTrue(picker, "no file picker after tapping Open a PDF")
        dismissPickerIfAny()
    }

    func test2SamplePDF() throws {
        launch(["-QSOpenSamplePDF"])
        // the welcome screen goes away when the PDF opens
        let gone = button("Open a PDF").waitForNonExistence(timeout: 45)
        note("welcome closed after sample PDF opened: \(gone)")
        sleep(4)
        shot("sample-pdf-open")
        XCTAssertTrue(gone, "sample PDF did not open")

        checkTouchTargets("PDF open")
        leaveEditIfOn()

        XCTAssertTrue(fingerTap("Takeoff"), "tap on Takeoff did not reach the page")
        shot("after-tap-takeoff")
        // the Windows Takeoff tab's tools, all in view without scrolling
        for label in ["Calibrate", "Length", "Area", "Count"] {
            XCTAssertTrue(onScreen(label), "\(label) is not fully on screen after Takeoff")
        }
        checkTouchTargets("Takeoff open")
        XCTAssertTrue(fingerTap("Calibrate"), "tap on Calibrate did not reach the page")
        shot("after-tap-calibrate")
        if fingerTap("Length") {
            // two finger taps on the plan: a length line between them
            let wf = web.frame
            for (x, y) in [(0.30, 0.30), (0.70, 0.30)] {
                app.coordinate(withNormalizedOffset: .zero)
                    .withOffset(CGVector(dx: wf.minX + wf.width * x, dy: wf.minY + wf.height * y)).tap()
                sleep(1)
            }
            note("after Length taps: \(probe())")
            shot("after-length-two-taps")
        } else {
            XCTFail("tap on Length did not reach the page")
        }
        fingerTap("Takeoff")
        shot("takeoff-closed")

        // Edit may start on (web 1.1.60-w6c) or off (w6a). iPhone: the
        // edit bar's Done means it is on. iPad (Windows-style toolbar):
        // the Edit toggle's value is 1.
        if editIsOn() {
            note("Edit was already on; turning it off first")
            fingerTap(isPhone && button("Done").exists ? "Done" : "Edit")
        }
        XCTAssertTrue(fingerTap("Edit"), "tap on Edit did not reach the page")
        shot("after-tap-edit")
        let phone = UIDevice.current.userInterfaceIdiom == .phone
        let editTools = phone ? ["Done", "Select", "Text", "White-out", "Delete", "Save PDF"]
                              : ["Select", "Text", "White-out", "Delete", "Save Job"]
        for label in editTools {
            XCTAssertTrue(onScreen(label), "\(label) is not fully on screen in Edit")
        }
        checkTouchTargets("Edit on")
        XCTAssertTrue(fingerTap(phone ? "Done" : "Edit"), "tap to leave Edit did not reach the page")
        shot("after-edit-off")
        for label in ["More", "⋯"] {
            if button(label).exists { fingerTap(label); shot("after-tap-more"); checkTouchTargets("More sheet"); break }
        }
    }

    /// Turned on its side: iPhone keeps the big-button layout (the web view
    /// zooms the page), iPad its Windows-style toolbar; Takeoff's scale
    /// and Length still in reach, every button 44 pt.
    func test3Landscape() throws {
        XCUIDevice.shared.orientation = .landscapeLeft
        defer { XCUIDevice.shared.orientation = .portrait }
        launch(["-QSOpenSamplePDF"])
        let gone = button("Open a PDF").waitForNonExistence(timeout: 45)
        sleep(4)
        note("landscape screen=\(screenFrame.size) web=\(web.frame)")
        shot("landscape-pdf-open")
        XCTAssertTrue(gone, "sample PDF did not open")
        checkTouchTargets("landscape, PDF open")
        leaveEditIfOn()
        XCTAssertTrue(fingerTap("Takeoff"), "tap on Takeoff did not reach the page")
        shot("landscape-takeoff")
        for label in ["Calibrate", "Length"] {
            XCTAssertTrue(onScreen(label), "\(label) is not fully on screen in landscape")
        }
        checkTouchTargets("landscape, Takeoff open")
    }

    /// Hittable web buttons as "label@x,y,w,h" (for before/after checks).
    private func buttonSet() -> [String: CGRect] {
        // one snapshot of the tree: element queries go stale while the page
        // changes (Xcode 27 run 50334817519: "No matches found for Element
        // at index 31")
        var out: [String: CGRect] = [:]
        let screen = screenFrame
        guard let root = try? web.snapshot() else { return out }
        var stack: [XCUIElementSnapshot] = [root]
        while let e = stack.popLast() {
            stack.append(contentsOf: e.children)
            guard e.elementType == .button || e.elementType == .toggle else { continue }
            let f = e.frame
            if f.isEmpty || !screen.intersects(f) { continue }
            out["\(e.label)@\(Int(f.minX)),\(Int(f.minY)),\(Int(f.width))x\(Int(f.height))"] = f
        }
        return out
    }

    /// iPad toolbar (Roger, Dec 7, on a real iPad with web w6f): the ">>"
    /// menu opened as a sliver and the far-left top-row button seemed to do
    /// nothing. Both are tapped here and must visibly do something.
    func test4PadToolbarMenuAndFarLeft() throws {
        if UIDevice.current.userInterfaceIdiom != .pad {
            throw XCTSkip("iPad toolbar only")
        }
        launch(["-QSOpenSamplePDF"])
        XCTAssertTrue(button("Open a PDF").waitForNonExistence(timeout: 45), "sample PDF did not open")
        sleep(4)
        if editIsOn() { note("Edit was on; turning it off for the toolbar check"); fingerTap("Edit") }
        shot("pad-toolbar-before")
        // the far-left button in the top row (run 47885377378 picked the
        // edit row's Select, 50 pt lower, which changes nothing by design)
        // iOS 27 (Xcode 27 run 50321574903): the web view's buttons can take
        // several seconds to reach the accessibility tree after a PDF opens,
        // so wait for them instead of reading an empty set.
        var all = buttonSet()
        for _ in 0..<20 where all.isEmpty { sleep(1); all = buttonSet() }
        let topY = all.values.map { $0.minY }.min() ?? 0
        let top = all.filter { $0.value.minY < topY + 12 }
        guard let left = top.min(by: { $0.value.minX < $1.value.minX }) else {
            XCTFail("no buttons in the top row"); return
        }
        note("far-left top-row button: \(left.key)")
        let before = buttonSet()
        let probeBefore = probe()
        app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: left.value.midX, dy: left.value.midY)).tap()
        sleep(2)
        shot("pad-after-far-left")
        let probeAfter = probe()
        // Open (w6h and later) brings up the Files picker, a native sheet.
        // iOS 27 can take well over 15 s to show it over an open PDF (Xcode 27
        // run 50350746885: the picker came up late and then covered the >>
        // tap), so wait longer when the click went to Open.
        let wasOpen = probeAfter != probeBefore &&
            (probeAfter.contains("qsWebOpen") || probeAfter.contains("fileInput"))
        note("far-left probe: '\(probeAfter)' (Open: \(wasOpen))")
        let picker = filePickerShown(timeout: wasOpen ? 40 : 15)
        let after = buttonSet()
        let changed = Set(after.keys).symmetricDifference(Set(before.keys))
        note("far-left tap changed \(changed.count) buttons: \(changed.prefix(8).joined(separator: " | ")); file picker: \(picker)")
        XCTAssertTrue(picker || !changed.isEmpty, "tapping the far-left top-row button changed nothing on screen")
        if picker {
            dismissPickerIfAny()
            sleep(2)
        } else if !wasOpen {
            // put it back (a second tap)
            app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: left.value.midX, dy: left.value.midY)).tap()
            sleep(2)
        }
        // a picker that came up late must not cover the >> tap
        if filePickerShown(timeout: 3) { dismissPickerIfAny(); sleep(2) }

        // the ">>" menu
        let menuLabels = ["Tools", "More", "»", ">>", "⋯"]
        guard let label = menuLabels.first(where: { button($0).exists }) else {
            dumpBottom(); XCTFail("no >> menu button found"); return
        }
        let before2 = buttonSet()
        XCTAssertTrue(fingerTap(label), "tap on the >> menu did not reach the page")
        shot("pad-after-menu")
        let after2 = buttonSet()
        let opened = after2.filter { before2[$0.key] == nil }
        let widths = opened.values.map { $0.width }.sorted()
        note("menu opened \(opened.count) new buttons, widths \(widths.map { Int($0) })")
        XCTAssertGreaterThanOrEqual(opened.count, 3, "the >> menu showed fewer than 3 items")
        if !widths.isEmpty {
            let median = widths[widths.count / 2]
            XCTAssertGreaterThanOrEqual(median, 120, "the >> menu items are a sliver (median width \(Int(median)) pt)")
        }
        checkTouchTargets("iPad >> menu open")
    }

    /// A PDF handed over by another app (Mail's "Open in QuantiSheet", Files
    /// "Always Open With"): iOS gives the app a copy in Documents/Inbox and
    /// a file URL. The PDF must open in the viewer, and Save PDF must hand
    /// the saved file back out through the system share sheet.
    func test5OpenFromAnotherAppAndSaveBack() throws {
        launch(["-QSOpenInboxPDF"])
        let gone = button("Open a PDF").waitForNonExistence(timeout: 45)
        note("welcome closed after the handed-over PDF opened: \(gone)")
        sleep(4)
        shot("inbox-pdf-open")
        XCTAssertTrue(gone, "the PDF handed over from another app did not open")
        XCTAssertFalse(app.alerts.firstMatch.exists, "an error box appeared: \(app.alerts.firstMatch.label)")
        let named = web.staticTexts.matching(NSPredicate(format: "label CONTAINS 'M201'")).firstMatch.exists
            || app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'M201'")).firstMatch.exists
        note("file name 'Plan From Mail M201' visible: \(named)")

        // Save PDF, straight away or from Edit (iPhone keeps it in the edit bar)
        if !button("Save PDF").exists && !editIsOn() { fingerTap("Edit") }
        if !button("Save PDF").exists {
            for label in ["Tools", "More", "»", ">>", "⋯"] where button(label).exists {
                fingerTap(label); break
            }
        }
        XCTAssertTrue(fingerTap("Save PDF", settle: 4), "tap on Save PDF did not reach the page")
        // a copy from Mail can't be saved over: the app says so and offers Save to Files
        let box = app.alerts.firstMatch
        let said = box.waitForExistence(timeout: 20)
        note("box after Save PDF of a copy: \(said ? box.label : "none") / " +
             box.staticTexts.allElementsBoundByIndex.map { $0.label }.joined(separator: " | "))
        shot("inbox-pdf-save-copy-box")
        XCTAssertTrue(said && box.label.contains("copy"), "Save PDF of a Mail copy did not explain it was a copy")
        if box.buttons["Save to Files…"].exists { box.buttons["Save to Files…"].tap() }
        let sheet = app.otherElements["ActivityListView"].waitForExistence(timeout: 20)
            || app.buttons["Save to Files"].exists
            || app.cells["Save to Files"].exists
            || app.staticTexts["Save to Files"].exists
        note("share sheet after Save PDF: \(sheet)")
        shot("inbox-pdf-save-share-sheet")
        XCTAssertTrue(sheet, "Save PDF did not bring up the share sheet (Save to Files, Mail...)")
        for name in ["Close", "Cancel"] {
            let b = app.buttons[name].firstMatch
            if b.exists && b.isHittable { b.tap(); break }
        }
    }

    /// Opened in place (Files "Always Open With", or an app that shares the
    /// original): add text, Save PDF, and the original file itself must
    /// change. The app's Debug-only check reads the file back after saving
    /// (bytes changed, still a PDF, the typed word in its text).
    func test6OpenInPlaceEditSaveOverOriginal() throws {
        launch(["-QSOpenInPlacePDF"], env: ["QS_SAVE_PROBE": "QSPROBE"])
        let gone = button("Open a PDF").waitForNonExistence(timeout: 45)
        sleep(4)
        shot("inplace-pdf-open")
        XCTAssertTrue(gone, "the in-place PDF did not open")

        // Edit on, Text, a tap on the plan, type a word
        if !editIsOn() { fingerTap("Edit") }
        if fingerTap("Text") {
            let wf = web.frame
            app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: wf.minX + wf.width * 0.45, dy: wf.minY + wf.height * 0.22)).tap()
            sleep(2)
            if app.keyboards.firstMatch.waitForExistence(timeout: 5) {
                app.typeText("QSPROBE")
            } else {
                note("no keyboard after tapping the plan with Text; nothing typed")
            }
            sleep(1)
            // click off the box so it is committed
            app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: wf.minX + wf.width * 0.8, dy: wf.minY + wf.height * 0.12)).tap()
            sleep(1)
        } else {
            note("Text tool not found; saving without a typed word")
        }
        shot("inplace-after-text")
        if !button("Save PDF").exists {
            for label in ["Tools", "More", "»", ">>", "⋯"] where button(label).exists {
                fingerTap(label); break
            }
        }
        XCTAssertTrue(fingerTap("Save PDF", settle: 4), "tap on Save PDF did not reach the page")
        let box = app.alerts.firstMatch
        XCTAssertTrue(box.waitForExistence(timeout: 25), "no box after Save PDF")
        let texts = box.staticTexts.allElementsBoundByIndex.map { $0.label }.joined(separator: " | ")
        note("box after Save PDF in place: \(box.label) / \(texts)")
        shot("inplace-saved-box")
        XCTAssertEqual(box.label, "Saved", "Save PDF did not save over the original: \(texts)")
        XCTAssertTrue(texts.contains("changed=true"), "the original file did not change: \(texts)")
        XCTAssertTrue(texts.contains("pdf=true"), "the original is no longer a PDF: \(texts)")
        note("typed word in the saved file: \(texts.contains("QSPROBE=true"))")
        XCTAssertTrue(box.buttons["Share a Copy…"].exists, "no Share a Copy choice after saving")
        box.buttons["OK"].tap()
    }

    /// Fill Bid Form from Excel (web 1.1.60-w6q): Bid Tools opens (on a
    /// phone from the bottom bar or More tools), the Bid Form from Excel
    /// tab's buttons are in reach, and Spreadsheet… brings up the Files
    /// picker (where an iPhone user picks the .xlsx each time).
    func test7BidFormFromExcel() throws {
        launch(["-QSOpenSamplePDF"])
        XCTAssertTrue(button("Open a PDF").waitForNonExistence(timeout: 45), "sample PDF did not open")
        sleep(4)
        leaveEditIfOn()
        if !button("Bid Tools").exists || !button("Bid Tools").isHittable {
            for more in ["More tools", "More", "\u{22EF}"] where button(more).exists {
                fingerTap(more); sleep(1); break
            }
        }
        shot("bid-before-open")
        XCTAssertTrue(fingerTap("Bid Tools"), "tap on Bid Tools did not reach the page")
        sleep(1)
        shot("bid-tools-open")
        XCTAssertTrue(fingerTap("Bid Form from Excel"), "tap on the Bid Form from Excel tab did not reach the page")
        sleep(1)
        shot("bid-form-tab")
        for label in ["Spreadsheet\u{2026}", "Find Bid Form", "Fill & Check"] {
            XCTAssertTrue(onScreen(label), "\(label) is not fully on screen in Bid Form from Excel")
        }
        checkTouchTargets("Bid Form from Excel")
        XCTAssertTrue(fingerTap("Spreadsheet\u{2026}", settle: 3), "tap on Spreadsheet… did not reach the page")
        let picker = filePickerShown(timeout: 20)
        note("file picker shown after Spreadsheet…: \(picker)")
        shot("bid-spreadsheet-picker")
        XCTAssertTrue(picker, "no file picker after tapping Spreadsheet…")
        dismissPickerIfAny()
    }

    /// Web 1.1.61-w6u: an iPhone starts on the main tools (Open, Edit,
    /// Fill & Sign, Takeoff, More tools) with Edit off, so Estimate and the
    /// others are not hidden behind the edit bar (a user could not find
    /// Estimate, Dec 9). Nothing is tapped before the check.
    func test8PhoneStartsOnMainTools() throws {
        guard isPhone else { throw XCTSkip("iPhone only") }
        launch(["-QSOpenSamplePDF"])
        XCTAssertTrue(button("Open a PDF").waitForNonExistence(timeout: 45), "sample PDF did not open")
        sleep(4)
        shot("phone-start-pdf-open")
        XCTAssertFalse(button("Done").exists, "Edit is on at start: the edit bar hides the main tools")
        for label in ["Open", "Edit", "Takeoff", "More tools"] {
            XCTAssertTrue(onScreen(label), "\(label) is not on screen at start")
        }
        XCTAssertTrue(fingerTap("More tools"), "tap on More tools did not reach the page")
        sleep(1)
        shot("phone-more-tools")
        XCTAssertTrue(onScreen("Estimate"), "Estimate is not in More tools")
    }
}
