import SwiftUI
import UIKit
import UniformTypeIdentifiers

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @StateObject private var web = WebViewController()

    var body: some View {
        WebViewRepresentable(controller: web)
            // Edge to edge: no native bars around the web UI. The web page
            // is given viewport-fit=cover so it can use safe-area insets
            // (notch, Dynamic Island, home indicator) itself.
            .ignoresSafeArea()
            .background(Color(red: 246/255, green: 248/255, blue: 247/255))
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
            .sheet(item: $model.exported) { file in
                ShareSheet(items: [file.url])
            }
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
