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

    private func launch(_ extra: [String] = []) {
        app = XCUIApplication()
        app.launchArguments = ["-QSTapProbe"] + extra
        app.launch()
        XCTAssertTrue(web.waitForExistence(timeout: 30), "web view did not appear")
    }

    /// A web button by its visible text (first match that is on screen).
    /// (Web buttons with a title= expose "Text title..." or the title as
    /// their label, so a label that starts with the text also counts.)
    private func button(_ label: String) -> XCUIElement {
        let exact = web.buttons.matching(NSPredicate(format: "label == %@", label)).firstMatch
        if exact.exists { return exact }
        return web.buttons.matching(NSPredicate(
            format: "label == %@ OR label BEGINSWITH %@", label, label + " ")).firstMatch
    }

    /// Tap like a finger: at the centre of the element's frame on screen.
    @discardableResult
    private func fingerTap(_ label: String, wait: TimeInterval = 10, settle: UInt32 = 2) -> Bool {
        let b = button(label)
        guard b.waitForExistence(timeout: wait) else {
            note("MISSING button '\(label)'")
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
        let got = after != before
        note("tap '\(label)': probe before='\(before)' after='\(after)' -> \(got ? "WEB GOT THE TAP" : "NO CLICK REACHED THE WEB PAGE")")
        return got
    }

    private func dismissPickerIfAny() {
        // The Files picker (UIDocumentPicker) or WebKit's file menu
        for name in ["Cancel", "Close", "Done"] {
            let b = app.buttons[name].firstMatch
            if b.exists && b.isHittable { b.tap(); sleep(1); return }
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

        XCTAssertTrue(fingerTap("Service tools"), "tap on Service tools did not reach the page")
        shot("after-tap-service-tools")

        app.terminate(); launch()
        XCTAssertTrue(button("Open a PDF").waitForExistence(timeout: 45))
        sleep(2)
        XCTAssertTrue(fingerTap("Open a PDF", settle: 3), "tap on Open a PDF did not reach the page")
        let picker = app.buttons["Cancel"].firstMatch.waitForExistence(timeout: 8)
            || app.navigationBars.firstMatch.exists
            || app.buttons["Browse"].firstMatch.exists
            || app.staticTexts["Recents"].firstMatch.exists
            || app.buttons["Choose File"].firstMatch.exists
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

        XCTAssertTrue(fingerTap("Takeoff"), "tap on Takeoff did not reach the page")
        shot("after-tap-takeoff")
        if button("Calibrate").exists {
            fingerTap("Calibrate")
            shot("after-tap-calibrate")
        }
        if fingerTap("Length") {
            // two finger taps on the plan: a length line between them
            let wf = web.frame
            for (x, y) in [(0.30, 0.45), (0.70, 0.45)] {
                app.coordinate(withNormalizedOffset: .zero)
                    .withOffset(CGVector(dx: wf.minX + wf.width * x, dy: wf.minY + wf.height * y)).tap()
                sleep(1)
            }
            note("after Length taps: \(probe())")
            shot("after-length-two-taps")
        }
        fingerTap("Takeoff")
        XCTAssertTrue(fingerTap("Edit"), "tap on Edit did not reach the page")
        shot("after-tap-edit")
        fingerTap("Edit")
        for label in ["More", "⋯"] {
            if button(label).exists { fingerTap(label); shot("after-tap-more"); break }
        }
    }
}
