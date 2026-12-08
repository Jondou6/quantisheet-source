import Foundation
import UIKit
import WebKit

/// Test-only helpers, compiled into Debug builds only (simulator UI tests).
/// Release / TestFlight builds never contain them.
#if DEBUG
enum TestHooks {
    static var args: [String] { ProcessInfo.processInfo.arguments }

    /// "-QSLegacyLayout": the build-6 layout (web view under the status bar,
    /// none of the bridge's touch changes), for before/after screenshots.
    static var legacy: Bool { args.contains("-QSLegacyLayout") }

    /// "-QSTapProbe": a small red label in the page counts the clicks the
    /// web page receives and names the last element clicked, so a UI test
    /// screenshot proves a finger tap reached the web app.
    static func install(into config: WKWebViewConfiguration) {
        if legacy {
            config.userContentController.addUserScript(WKUserScript(
                source: "window.__qsLegacyLayout = true;",
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        guard args.contains("-QSTapProbe") else { return }
        let js = """
        (function () {
          if (window.__qsTapProbe) return; window.__qsTapProbe = true;
          var n = 0, last = "none", downs = 0, downOn = "none";
          function nameOf(t) {
            var el = t && t.closest ? (t.closest("button,[id]") || t) : t;
            return (el && (el.id || el.textContent || el.tagName) || "?").toString().trim().slice(0, 24);
          }
          function badge() {
            if (!document.body) return;
            var b = document.getElementById("qsTapProbe");
            if (!b) {
              b = document.createElement("div");
              b.id = "qsTapProbe";
              b.setAttribute("role", "status");
              b.style.cssText = "position:fixed;left:8px;top:40%;z-index:2147483647;" +
                "background:#b00020;color:#fff;font:700 12px system-ui;padding:3px 6px;" +
                "border-radius:5px;pointer-events:none;opacity:.9";
              document.body.appendChild(b);
            }
            // after " | ": touches that reached the page (pointerdown) and
            // what was under them, to tell "no touch" from "touch, no click"
            b.textContent = "TAP PROBE taps " + n + " last " + last + " | down " + downs + " on " + downOn;
          }
          document.addEventListener("click", function (e) {
            n++;
            last = nameOf(e.target);
            badge();
          }, true);
          document.addEventListener("pointerdown", function (e) {
            downs++;
            downOn = nameOf(e.target) + "@" + Math.round(e.clientX) + "," + Math.round(e.clientY);
            badge();
          }, true);
          document.addEventListener("DOMContentLoaded", badge);
          window.addEventListener("load", badge);
        })();
        """
        config.userContentController.addUserScript(
            WKUserScript(source: js, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
    }

    /// "-QSOpenSamplePDF": draw a one-page sample floor plan and open it the
    /// same way a PDF from Files or Mail is opened.
    ///
    /// "-QSOpenInboxPDF": the same plan, saved where iOS puts a copy of a
    /// Mail attachment or a file another app hands over (Documents/Inbox),
    /// then opened through the same path as an "Open in QuantiSheet" URL.
    @MainActor
    static func openSampleIfAsked(_ model: AppModel) {
        let url: URL
        if args.contains("-QSOpenSamplePDF") {
            url = FileManager.default.temporaryDirectory.appendingPathComponent("Sample Plan A101.pdf")
        } else if args.contains("-QSOpenInPlacePDF") {
            // stands in for a file another app or iCloud Drive shares in
            // place (the simulator test can't put one outside the app)
            let dir = FileManager.default.temporaryDirectory.appendingPathComponent("InPlace", isDirectory: true)
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            url = dir.appendingPathComponent("Plan In Place P301.pdf")
        } else if args.contains("-QSOpenInboxPDF") {
            let inbox = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
                .appendingPathComponent("Inbox", isDirectory: true)
            try? FileManager.default.createDirectory(at: inbox, withIntermediateDirectories: true)
            url = inbox.appendingPathComponent("Plan From Mail M201.pdf")
        } else {
            return
        }
        let page = CGRect(x: 0, y: 0, width: 1224, height: 792)   // 17 x 11 in
        let data = UIGraphicsPDFRenderer(bounds: page).pdfData { ctx in
            ctx.beginPage()
            let title: [NSAttributedString.Key: Any] = [.font: UIFont.boldSystemFont(ofSize: 28)]
            let small: [NSAttributedString.Key: Any] = [.font: UIFont.systemFont(ofSize: 16)]
            ("SAMPLE PLAN A101 - FLOOR PLAN" as NSString).draw(at: CGPoint(x: 60, y: 40), withAttributes: title)
            ("SCALE: 1/4\" = 1'-0\"   (room is 40 ft x 24 ft)" as NSString)
                .draw(at: CGPoint(x: 60, y: 80), withAttributes: small)
            UIColor.black.setStroke()
            let room = UIBezierPath(rect: CGRect(x: 160, y: 180, width: 720, height: 432))
            room.lineWidth = 6
            room.stroke()
            let wall = UIBezierPath()
            wall.move(to: CGPoint(x: 520, y: 180)); wall.addLine(to: CGPoint(x: 520, y: 470))
            wall.lineWidth = 4
            wall.stroke()
            let dim = UIBezierPath()
            dim.move(to: CGPoint(x: 160, y: 650)); dim.addLine(to: CGPoint(x: 880, y: 650))
            dim.lineWidth = 1.5
            dim.stroke()
            ("40'-0\"" as NSString).draw(at: CGPoint(x: 500, y: 656), withAttributes: small)
            ("OFFICE" as NSString).draw(at: CGPoint(x: 300, y: 380), withAttributes: small)
            ("SHOP" as NSString).draw(at: CGPoint(x: 680, y: 380), withAttributes: small)
            for x in stride(from: 940.0, through: 1120.0, by: 60.0) {
                UIBezierPath(ovalIn: CGRect(x: x, y: 300, width: 24, height: 24)).stroke()
            }
            ("FIXTURES (COUNT)" as NSString).draw(at: CGPoint(x: 940, y: 340), withAttributes: small)
        }
        do {
            try data.write(to: url, options: .atomic)
            model.receive(url, inPlace: args.contains("-QSOpenInPlacePDF") ? true : nil)
        } catch {
            model.alertMessage = "Sample PDF failed: \(error.localizedDescription)"
        }
    }
}
#endif
