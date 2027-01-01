# QuantiSheet for iPhone and iPad (native shell)

A thin native iOS 17+ app (SwiftUI + WKWebView) around the QuantiSheet web
build (PDF.js + Pyodide). It is a universal app for iPhone and iPad. Main
purpose: open a PDF from Mail with Share / "Open in" > QuantiSheet, with
no saving first, and have it feel like the QuantiSheet website rather than
a stock Apple shell.

## Why the web build is bundled (offline)
- The web build is 52 MB unpacked (286 files, Pyodide 42 MB). That is fine
  inside the app, and it makes the app work with no internet.
- The live site could change under the app; a pinned, SHA-256-checked copy
  (`web-manifest.sha256`, 1.1.60-w5m) keeps app and web in step.
- App Review 4.2: bundled content shows it is more than a website shortcut.
- `pyodide/` (42 MB) isn't in git, so CI downloads the files from
  https://quantisheet.com/app/ and checks each SHA-256.
- If the bundled copy is missing, the app falls back to the live site
  (launch argument `-QSUseLiveSite` forces that).
- Phone layout fixes land in the web build (a separate web-app change).
  This shell picks them up the next time the pinned bundle is refreshed.

## How it loads
`BundledWebSchemeHandler` serves `WebContent/` as `qs-app://app/...` through
`WKURLSchemeHandler`. A custom scheme gives a normal, stable origin, so
fetch(), ES modules, the PDF.js worker and WebAssembly work, and the web
app's IndexedDB "Recent jobs" persist. (file:// has a null origin.)
UNVERIFIED until a CI simulator run that gets past compile.

The web view is edge to edge (no native navigation bar). Bounce and
automatic safe-area insets on the scroll view are off, and the injected
bridge adds `viewport-fit=cover` so the web UI can use
`env(safe-area-inset-*)` for the notch and the home indicator.

## Opening a PDF from Mail
- `Info.plist`: `CFBundleDocumentTypes` with `com.adobe.pdf`, role Editor,
  `LSHandlerRank` Default (so QuantiSheet can be picked as the app PDFs
  always open in: iOS/iPadOS 26 Files > Get Info > Always Open With);
  `LSSupportsOpeningDocumentsInPlace` true;
  `UISupportsDocumentBrowser` false. These keys apply on iPhone and iPad.
- SwiftUI `.onOpenURL` > `AppModel.receive`: security-scoped read with
  `NSFileCoordinator`, PDF header check, queued until the page is ready.
- The bytes go to the page in 3 MB base64 chunks and are opened with
  `PDFViewerApplication.open({ data, originalUrl })`, the same entry
  `web-jobs.js` uses for Recent jobs.

## Saving files back
`Web/native-bridge.js` (injected at document start) catches the web app's
`<a download>` blob clicks (Save PDF, CSV, Excel, job) and sends the bytes
to native, which shows the system share sheet (Save to Files, AirDrop,
Mail, Print).

## Build locally on a Mac
    python3 packaging/ipad/tools/check_project.py
    python3 packaging/ipad/tools/fetch_web_bundle.py
    cd packaging/ipad && xcodegen generate
    open QuantiSheetiPad.xcodeproj

CI: `.github/workflows/ipad-build.yml` (macos-26, branch `ipad`) tests an
iPad simulator and an iPhone simulator. Apple portal: `APPLE_STEPS.md`.

## Printing
The web app's Print Preview (web build w10f and later) makes one
print-ready PDF (the drawing kept as lines) and hands it over marked for
printing (`exportBegin` with `print: true`). `AppModel.printPDF` sends it to
iOS's print screen (AirPrint, `UIPrintInteractionController`); without
printing the share sheet opens instead. Older web builds keep the share
sheet, which has Print too.
