import SwiftUI
import UIKit
import WebKit

/// Owns the WKWebView that shows the bundled QuantiSheet web app.
@MainActor
final class WebViewController: NSObject, ObservableObject {
    static let liveURL = URL(string: "https://quantisheet.com/app/pdfjs/web/viewer.html")!

    let webView: WKWebView
    let usesBundledWeb: Bool
    var isPageLoaded = false
    /// PDFs being passed to the page right now
    private var handoffs = 0
    weak var model: AppModel?

    private let chunkSize = 3 * 1024 * 1024

    init(forceLive: Bool = ProcessInfo.processInfo.arguments.contains("-QSUseLiveSite")) {
        let bundled = !forceLive && BundledWebSchemeHandler.bundleAvailable()
        usesBundledWeb = bundled

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()          // keep Recent jobs between launches
        config.allowsInlineMediaPlayback = true
        // Mobile pages on iPad too (iPadOS otherwise asks for the desktop
        // site, which ignores the touch layout's viewport).
        config.defaultWebpagePreferences.preferredContentMode = .mobile
        if bundled {
            config.setURLSchemeHandler(
                BundledWebSchemeHandler(root: BundledWebSchemeHandler.bundledWebRoot()),
                forURLScheme: BundledWebSchemeHandler.scheme)
        }
        #if DEBUG
        TestHooks.install(into: config)
        #endif
        if let bridgeURL = Bundle.main.url(forResource: "native-bridge", withExtension: "js"),
           let source = try? String(contentsOf: bridgeURL, encoding: .utf8) {
            config.userContentController.addUserScript(
                WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        let touch = TouchWebView(frame: .zero, configuration: config)
        // iPhone only: the iPad keeps the wide page and its Windows-style
        // toolbar (Roger, Dec 7), made finger-sized by native-bridge.js
        touch.touchLayout = UIDevice.current.userInterfaceIdiom == .phone
        #if DEBUG
        if TestHooks.legacy { touch.touchLayout = false }
        #endif
        webView = touch
        super.init()
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = false
        webView.allowsLinkPreview = false
        // No rubber-banding, and no automatic safe-area insets on the
        // scroll view (those would stack on top of the web page's own
        // safe-area padding and look like a native gap or double toolbar).
        webView.scrollView.bounces = false
        webView.scrollView.alwaysBounceVertical = false
        webView.scrollView.alwaysBounceHorizontal = false
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        let pageColor = UIColor(red: 246/255, green: 248/255, blue: 247/255, alpha: 1)
        webView.backgroundColor = pageColor
        webView.scrollView.backgroundColor = pageColor
        webView.isOpaque = true
        #if DEBUG
        webView.isInspectable = true
        #endif
        config.userContentController.add(WeakScriptMessageHandler(self), name: "qs")
    }

    func load() {
        isPageLoaded = false
        let url = usesBundledWeb ? BundledWebSchemeHandler.startURL : Self.liveURL
        webView.load(URLRequest(url: url))
    }

    /// Send PDF bytes to the web app in base64 chunks and open them with
    /// PDFViewerApplication.open({ data }).
    func openPDF(name: String, data: Data) {
        Task { @MainActor in
            // A real phone can be slower than the simulator: the page may
            // still be starting, or reset itself, right after the hand-off
            // (Jon, Dec 9, build 13: QuantiSheet came up on the start screen
            // with no PDF and no message). So check that the PDF really is
            // open afterwards, try once more, and say so if it still is not.
            handoffs += 1
            defer { handoffs -= 1 }
            let tries = 3
            for attempt in 1...tries {
                // The page may be reloading: iOS often stops a page that sat
                // in the background, and it starts again from the start
                // screen. Wait for it, then send.
                var waited = 0
                while !isPageLoaded && waited < 120 {
                    try? await Task.sleep(nanoseconds: 250_000_000); waited += 1
                }
                if waited > 0 { model?.logHandoff("waited \(waited / 4) s for the page") }
                do {
                    try await sendPDF(name: name, data: data)
                    try? await Task.sleep(nanoseconds: 2_500_000_000)
                    let pages = try await webView.callAsyncJavaScript(
                        "const a = window.PDFViewerApplication; return (a && a.pdfDocument) ? a.pagesCount : 0",
                        arguments: [:], in: nil, contentWorld: .page) as? Int ?? 0
                    model?.logHandoff("try \(attempt): \(name) open in the page with \(pages) pages")
                    if pages > 0 { return }
                } catch {
                    model?.logHandoff("try \(attempt): \(name) failed: \(error.localizedDescription)")
                    if attempt == tries {
                        model?.alertMessage = "\(name) couldn't be passed to QuantiSheet. \(error.localizedDescription)"
                        return
                    }
                }
                try? await Task.sleep(nanoseconds: 1_500_000_000)
            }
            model?.alertMessage = "\(name) was handed to QuantiSheet but did not open. " +
                "Tap Open a PDF and pick it from Files, and please tell us this happened."
        }
    }

    private func sendPDF(name: String, data: Data) async throws {
        _ = try await webView.callAsyncJavaScript(
            "window.QSNativeBridge.openBegin(name)",
            arguments: ["name": name], in: nil, contentWorld: .page)
        var offset = 0
        while offset < data.count {
            let end = min(offset + chunkSize, data.count)
            let b64 = data.subdata(in: offset..<end).base64EncodedString()
            _ = try await webView.callAsyncJavaScript(
                "window.QSNativeBridge.openChunk(b64)",
                arguments: ["b64": b64], in: nil, contentWorld: .page)
            offset = end
        }
        _ = try await webView.callAsyncJavaScript(
            "await window.QSNativeBridge.openEnd()",
            arguments: [:], in: nil, contentWorld: .page)
    }
}

extension WebViewController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        guard message.name == "qs", message.frameInfo.isMainFrame else { return }
        model?.handleBridgeMessage(message.body)
    }
}

extension WebViewController: WKNavigationDelegate {
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        // The bridge also posts "ready" once PDF.js has initialized; this is
        // a fallback in case the injected script did not run.
        Task { @MainActor in
            try? await Task.sleep(nanoseconds: 1_500_000_000)
            if !self.isPageLoaded {
                self.isPageLoaded = true
                self.model?.flushPending()
            }
        }
    }

    /// iOS stopped the page's process (usually memory, on a large PDF).
    /// Without this the screen stays blank; load the app again and say why.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        model?.logHandoff("the page's process was stopped by iOS; reloading")
        if handoffs == 0 {
            model?.alertMessage = "QuantiSheet had to restart its page, so the PDF that was open " +
                "is closed. Please open it again."
        }
        load()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) {
        model?.alertMessage = "QuantiSheet couldn't load. \(error.localizedDescription)"
    }

    func webView(_ webView: WKWebView,
                 decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else {
            decisionHandler(.allow)
            return
        }
        // Links out of the app (a web link inside a PDF) open in Safari.
        if let scheme = url.scheme?.lowercased(), ["http", "https"].contains(scheme),
           url.host != "quantisheet.com", navigationAction.navigationType == .linkActivated {
            UIApplication.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }
}

extension WebViewController: WKUIDelegate {
    // target=_blank / window.open: external links go to Safari.
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url, let scheme = url.scheme?.lowercased(),
           ["http", "https", "mailto"].contains(scheme) {
            UIApplication.shared.open(url)
        }
        return nil
    }
}

/// The web app uses its finger layout (44 pt bars, big labelled buttons)
/// when the page is under 700 CSS px wide. An iPhone on its side is wider
/// than that: there the page is zoomed so it is 699 CSS px wide, the same
/// layout with every button bigger, instead of the desktop toolbar's
/// 28 pt buttons. (Build 1.1.60 (6) set a width=699 viewport from the
/// page instead; run B on Dec 7 showed it was ignored.) Off on iPad.
final class TouchWebView: WKWebView {
    static let touchWidth: CGFloat = 699
    var touchLayout = true

    override func layoutSubviews() {
        super.layoutSubviews()
        guard touchLayout else { return }
        let width = bounds.width
        guard width > 0 else { return }
        let zoom = width > Self.touchWidth ? width / Self.touchWidth : 1
        if abs(pageZoom - zoom) > 0.001 { pageZoom = zoom }
    }
}

/// Avoids the retain cycle WKUserContentController -> handler -> controller.
final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?
    init(_ target: WKScriptMessageHandler) { self.target = target }
    func userContentController(_ userContentController: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        target?.userContentController(userContentController, didReceive: message)
    }
}

struct WebViewRepresentable: UIViewRepresentable {
    let controller: WebViewController

    func makeUIView(context: Context) -> WKWebView {
        controller.webView.accessibilityIdentifier = "qsWebView"
        return controller.webView
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
