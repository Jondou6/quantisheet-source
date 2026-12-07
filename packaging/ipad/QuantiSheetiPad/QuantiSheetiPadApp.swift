import SwiftUI

@main
struct QuantiSheetiPadApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                // Mail's Share sheet / Files "Open in QuantiSheet", and files
                // opened from the Files app, arrive here as file URLs.
                .onOpenURL { url in
                    model.receive(url)
                }
        }
        // iPadOS menu bar / hardware keyboard: Cmd-O opens a PDF from Files.
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("About QuantiSheet and Source Code") { model.showAbout = true }
            }
            CommandGroup(replacing: .newItem) {
                Button("Open PDF…") { model.showImporter = true }
                    .keyboardShortcut("o", modifiers: .command)
            }
        }
    }
}
