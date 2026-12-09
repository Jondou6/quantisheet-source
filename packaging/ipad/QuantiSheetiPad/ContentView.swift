import SwiftUI
import UIKit
import UniformTypeIdentifiers

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @StateObject private var web = WebViewController()

    var body: some View {
        #if DEBUG
        if TestHooks.legacy {
            content(WebViewRepresentable(controller: web).ignoresSafeArea())
        } else {
            content(placedWebView)
        }
        #else
        content(placedWebView)
        #endif
    }

    private var placedWebView: some View {
        WebViewRepresentable(controller: web)
            // Build 6 (Dec 6 2026) ran the web view under the status bar and
            // Dynamic Island: the toolbar was drawn there and could not be
            // tapped. The web view now starts below the status bar (and
            // stays inside the left/right safe area in landscape). Only the
            // bottom runs to the screen edge; the web page pads its bottom
            // bar with env(safe-area-inset-bottom) for the home indicator.
            .ignoresSafeArea(.container, edges: .bottom)
            .ignoresSafeArea(.keyboard)
            .background(Color(red: 246/255, green: 248/255, blue: 247/255).ignoresSafeArea())
    }

    private func content<V: View>(_ webView: V) -> some View {
        webView
            .onAppear {
                web.model = model
                model.attach(web)
                web.load()
                #if DEBUG
                TestHooks.openSampleIfAsked(model)
                #endif
            }
            .fileImporter(isPresented: $model.showImporter,
                          allowedContentTypes: [.pdf],
                          allowsMultipleSelection: false) { result in
                if case .success(let urls) = result, let url = urls.first {
                    model.receive(url)
                }
            }
            .sheet(isPresented: $model.showAbout) { AboutView().environmentObject(model) }
            .sheet(item: $model.exported) { file in
                ShareSheet(items: [file.url])
            }
            .background(
                // Save PDF's result (saved over the original, or only a copy)
                Color.clear.alert(model.saveNotice?.title ?? "", isPresented: Binding(
                    get: { model.saveNotice != nil },
                    set: { if !$0 { model.saveNotice = nil } }), presenting: model.saveNotice) { notice in
                    Button(notice.offerLabel) {
                        model.saveNotice = nil
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                            model.exported = ExportedFile(url: notice.copy)
                        }
                    }
                    Button("OK", role: .cancel) { model.saveNotice = nil }
                } message: { notice in
                    Text(notice.message)
                }
            )
            .alert("QuantiSheet", isPresented: Binding(
                get: { model.alertMessage != nil },
                set: { if !$0 { model.alertMessage = nil } })) {
                Button("OK", role: .cancel) { model.alertMessage = nil }
            } message: {
                Text(model.alertMessage ?? "")
            }
    }
}

/// The system share sheet: save to Files, AirDrop, Mail, print...
struct ShareSheet: UIViewControllerRepresentable {
    let items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}
