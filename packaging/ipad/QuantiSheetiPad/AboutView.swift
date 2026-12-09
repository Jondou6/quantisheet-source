import SwiftUI

/// About, licence notice and the link to this build's source code.
/// PyMuPDF (inside the bundled web app's Python) is under the GNU AGPL-3.0
/// (Roger, Dec 7: the free licence stays), so everyone who gets the app
/// must be able to get the exact source of the build they have. Each
/// build's source is a public tag on Jondou6/quantisheet-source, named
/// like the web build's own link: v + version (iOS: v<version>-ios.<build>).
enum BuildInfo {
    static let sourceRepo = "https://github.com/Jondou6/quantisheet-source"
    /// The developer and publisher (the desktop's Help > About and the web
    /// build's start screen show the same name).
    static let developer = "Allstate Services LLC"

    static var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "?"
    }
    static var build: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "?"
    }
    /// The bundled web build's version (WebContent/version.json), e.g. 1.1.60-w6k.
    static var webVersion: String {
        guard let url = Bundle.main.url(forResource: "WebContent", withExtension: nil)?
                .appendingPathComponent("version.json"),
              let data = try? Data(contentsOf: url),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let v = json["version"] as? String else { return "?" }
        return v
    }
    static var appTag: String { "v\(version)-ios.\(build)" }
    static var appSourceURL: URL { URL(string: "\(sourceRepo)/tree/\(appTag)")! }
    static var webSourceURL: URL { URL(string: "\(sourceRepo)/tree/v\(webVersion)")! }
}

struct AboutView: View {
    @Environment(\.dismiss) private var dismiss
    @EnvironmentObject private var model: AppModel

    var body: some View {
        NavigationStack {
            List {
                Section {
                    LabeledContent("App", value: "\(BuildInfo.version) (\(BuildInfo.build))")
                    LabeledContent("Web build", value: BuildInfo.webVersion)
                    LabeledContent("Developer", value: BuildInfo.developer)
                        .accessibilityIdentifier("qsAboutDeveloper")
                }
                Section("Source code (AGPL-3.0)") {
                    Text("QuantiSheet includes PyMuPDF, which is licensed under the GNU Affero " +
                         "General Public License version 3 (AGPL-3.0). You can get the complete " +
                         "source code of this build, free, at the links below, and use, change " +
                         "and share it under that licence.")
                        .font(.footnote)
                    Link("Source code of this app build (\(BuildInfo.appTag))", destination: BuildInfo.appSourceURL)
                        .accessibilityIdentifier("qsAboutAppSource")
                    Link("Source code of the web build (v\(BuildInfo.webVersion))", destination: BuildInfo.webSourceURL)
                        .accessibilityIdentifier("qsAboutWebSource")
                    Link("GNU AGPL-3.0 licence text",
                         destination: URL(string: "https://www.gnu.org/licenses/agpl-3.0.html")!)
                }
                if !model.handoffLog.isEmpty {
                    Section("PDFs opened from other apps (this session)") {
                        Text(model.handoffLog.joined(separator: "\n"))
                            .font(.caption.monospaced())
                            .textSelection(.enabled)
                            .accessibilityIdentifier("qsAboutHandoffLog")
                    }
                }
                Section("Other open-source parts") {
                    Text("PDF.js (Apache-2.0), pdf-lib (MIT), Pyodide (MPL-2.0), " +
                         "Python (PSF), openpyxl (MIT), NumPy (BSD), OpenCV (Apache-2.0). " +
                         "Their licence texts are in the source code above.")
                        .font(.footnote)
                }
            }
            .navigationTitle("About QuantiSheet")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
        }
    }
}
