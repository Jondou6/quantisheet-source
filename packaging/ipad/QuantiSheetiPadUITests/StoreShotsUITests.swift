import XCTest

/// App Store screenshots (store-shots.yml, a 6.9-inch iPhone and a 13-inch
/// iPad): the start screen, a plan open, Takeoff with a measurement, and
/// Edit with text. No tap probe, so the screens are clean.
final class StoreShotsUITests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws { continueAfterFailure = true }
    override func tearDownWithError() throws { app?.terminate() }

    private var web: XCUIElement { app.webViews["qsWebView"] }

    private func save(_ name: String) {
        let a = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        a.name = "store-\(name)"
        a.lifetime = .keepAlways
        add(a)
    }

    private func el(_ label: String) -> XCUIElement {
        let q = web.descendants(matching: .any).matching(NSPredicate(
            format: "(label == %@ OR label BEGINSWITH %@) AND elementType != %d",
            label, label + " ", XCUIElement.ElementType.staticText.rawValue))
        return q.firstMatch
    }

    private func tap(_ label: String) -> Bool {
        let e = el(label)
        guard e.waitForExistence(timeout: 8), e.isHittable else { return false }
        e.tap()
        sleep(2)
        return true
    }

    private func launch(_ args: [String]) {
        app = XCUIApplication()
        app.launchArguments = args
        app.launch()
        XCTAssertTrue(web.waitForExistence(timeout: 30))
    }

    func testStoreScreenshots() throws {
        launch([])
        XCTAssertTrue(el("Open a PDF").waitForExistence(timeout: 45))
        sleep(3)
        save("1-start")

        app.terminate()
        launch(["-QSOpenSamplePDF"])
        XCTAssertTrue(el("Open a PDF").waitForNonExistence(timeout: 45))
        sleep(4)
        // Edit starts on in the web build: show the plan with the main tools
        if el("Done").exists { _ = tap("Done") }
        save("2-plan-open")

        if tap("Takeoff") {
            _ = tap("Use it")            // the scale printed on the sheet
            if tap("Length") {
                let f = web.frame
                for (x, y) in [(0.22, 0.30), (0.62, 0.30)] {
                    app.coordinate(withNormalizedOffset: .zero)
                        .withOffset(CGVector(dx: f.minX + f.width * x, dy: f.minY + f.height * y)).tap()
                    sleep(1)
                }
            }
            sleep(2)
            save("3-takeoff")
            _ = tap("Takeoff")
        }

        if tap("Edit") {
            if tap("Text") {
                let f = web.frame
                app.coordinate(withNormalizedOffset: .zero)
                    .withOffset(CGVector(dx: f.minX + f.width * 0.35, dy: f.minY + f.height * 0.2)).tap()
                sleep(2)
                if app.keyboards.firstMatch.waitForExistence(timeout: 4) {
                    app.typeText("Verify wall height on site")
                }
                app.coordinate(withNormalizedOffset: .zero)
                    .withOffset(CGVector(dx: f.minX + f.width * 0.85, dy: f.minY + f.height * 0.12)).tap()
                sleep(2)
            }
            save("4-edit")
        }
    }
}
