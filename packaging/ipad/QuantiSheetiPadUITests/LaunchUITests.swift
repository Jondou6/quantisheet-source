import XCTest

final class LaunchUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    /// The app launches, the web view appears, and the bundled QuantiSheet
    /// web page finishes loading (its start screen has a big "Open a PDF"
    /// button). One launch for both checks: with two, the second launch had
    /// to stop the first app while its web engine was still busy starting,
    /// and the iPad simulator twice timed out doing that ("Failed to
    /// terminate", builds 9 and 10, Dec 8).
    func testLaunchesAndBundledWebAppLoads() throws {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews["qsWebView"]
        XCTAssertTrue(web.waitForExistence(timeout: 30), "WKWebView did not appear")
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
