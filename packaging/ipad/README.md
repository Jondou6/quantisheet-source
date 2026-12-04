# QuantiSheet for iPad (native shell)

A thin native iPadOS 17+ app (SwiftUI + WKWebView) around the QuantiSheet
web build (PDF.js + Pyodide). Main purpose: open a PDF from Mail on the iPad
with Share / "Open in" > QuantiSheet, with no saving first.

## Why the web build is bundled (offline)
- The web build is 52 MB unpacked (286 files, Pyodide 42 MB). That is fine
  inside an iPad app, and it makes the app work with no internet.
- The live site could change under the app; a pinned, SHA-256-checked copy
  (`web-manifest.sha256`, 1.1.60-w5m) keeps app and web in step.
- App Review 4.2: bundled content shows it is more than a website shortcut.
- `pyodide/` (42 MB) isn't in git, so CI downloads the files from
  https://quantisheet.com/app/ and checks each SHA-256.
- If the bundled copy is missing, the app falls back to the live site
  (launch argument `-QSUseLiveSite` forces that).

## How it loads
`BundledWebSchemeHandler` serves `WebContent/` as `qs-app://app/...` through
`WKURLSchemeHandler`. A custom scheme gives a normal, stable origin, so
fetch(), ES modules, the PDF.js worker and WebAssembly work, and the web
app's IndexedDB "Recent jobs" persist. (file:// has a null origin.)
UNVERIFIED until the CI simulator run.

## Opening a PDF from Mail
- `Info.plist`: `CFBundleDocumentTypes` with `com.adobe.pdf`, role Viewer,
  `LSHandlerRank` Alternate; `LSSupportsOpeningDocumentsInPlace` true;
  `UISupportsDocumentBrowser` false.
- SwiftUI `.onOpenURL` > `AppModel.receive`: security-scoped read with
  `NSFileCoordinator`, PDF header check, queued until the page is ready.
- The bytes go to the page in 3 MB base64 chunks and are opened with
  `PDFViewerApplication.open({ data, originalUrl })`, the same entry
  `web-jobs.js` uses for Recent jobs.

## Saving files back
`Web/native-bridge.js` (injected at document start) catches the web app's
`<a download>` blob clicks (Save PDF, CSV, Excel, job) and sends the bytes
to native, which shows the iPad share sheet (Save to Files, AirDrop, Mail,
Print).

## Build locally on a Mac
    python3 packaging/ipad/tools/fetch_web_bundle.py
    cd packaging/ipad && xcodegen generate
    open QuantiSheetiPad.xcodeproj

CI: `.github/workflows/ipad-build.yml` (macos-26, branch `ipad`).
Apple portal: `APPLE_STEPS.md`.
