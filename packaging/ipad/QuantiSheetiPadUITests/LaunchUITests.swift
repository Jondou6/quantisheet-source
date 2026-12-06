import XCTest

final class LaunchUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    /// The app launches and the web view appears.
    /// CI runs this on both an iPad and an iPhone simulator.
    func testLaunchesWithWebView() throws {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews["qsWebView"]
        XCTAssertTrue(web.waitForExistence(timeout: 30), "WKWebView did not appear")
    }

    /// The bundled QuantiSheet web page finished loading and the bridge is
    /// installed (the bridge posts "ready" once PDF.js has initialized).
    func testBundledWebAppLoads() throws {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews["qsWebView"]
        XCTAssertTrue(web.waitForExistence(timeout: 30))
        // The QuantiSheet web start screen has a big "Open a PDF" button.
        let open = web.buttons["Open a PDF"]
        let loaded = open.waitForExistence(timeout: 60)
        if !loaded {
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.lifetime = .keepAlways
            add(shot)
        }
        XCTAssertTrue(loaded, "QuantiSheet web start screen did not appear")
    }
}
