# QuantiSheet for Android (phones and tablets)

A thin native Android app (Java + the system WebView) around the
QuantiSheet web build (PDF.js + Pyodide), for Google Play and for direct
install. It is the Android twin of the iPhone and iPad app in
`packaging/ipad`: the same pinned web build, the same page bridge, the same
behaviour for opening and saving.

## What it depends on
Nothing but Android itself: no libraries, no Google Play Services, no
Firebase, no ads, no analytics. So it runs the same on a Pixel, a Samsung,
a Fire tablet, a Chromebook, and on Android without Google apps such as
GrapheneOS (where the web view is Vanadium).

The app asks for **no permissions**, not even INTERNET. The whole web build
is inside the app, PDFs come in through the system file picker or from the
app that shares them, and nothing is downloaded or uploaded. The build
checks this (`aapt2 dump permissions` must list none). Cloud backup of the
app's data is off.

Android 8.0 (API 26) and later; built against and targeting Android 16
(API 36), which Google Play requires for new apps since 31 August 2026.

The bundled PDF viewer needs a web view based on Chromium 119 or later
("Android System WebView", updated through the app store). On an older
one the app says so at start instead of showing a blank page
(`checkWebViewVersion` in `MainActivity.java`).

## The web build is bundled (offline)
- `tools/prepare_assets.py` fills `app/src/main/assets/web` with the build
  pinned by `packaging/android/web-manifest.sha256` (1.1.62-w6v), using the
  iPhone and iPad app's own `fetch_web_bundle.py`: every file is fetched
  from https://quantisheet.com/app/ (or copied with `--source DIR`) and its
  SHA-256 checked. Files of the pin that the live site does not serve yet
  are kept in `web-overlay/` and checked the same way. Neither the web build nor Pyodide is kept in git.
- It also copies the iPhone and iPad app's `native-bridge.js`, unchanged.
  One bridge, two apps.

## How it loads
`WebAssets.java` serves the assets as
`https://appassets.androidplatform.net/...` from
`WebViewClient.shouldInterceptRequest`. That address is the one Android
keeps for an app's own files; it gives a real https origin, so fetch(), ES
modules, the PDF.js worker and WebAssembly work, and the web app's
IndexedDB "Recent jobs" persist. Requests to any other address are refused.

The viewer page gets one extra first script, `/_qsnative/bridge.js`:
`android-shim.js` (gives the bridge the
`window.webkit.messageHandlers.qs.postMessage` it expects, passing JSON to
the app's `QSAndroid` object), then `native-bridge.js`, then
`android-after.js`.

The web view sits inside the status bar, the navigation bar, the camera
cut-out and the keyboard (Android 15+ draws apps edge to edge), so no
button is under a system bar.

## Layouts
The web build picks its own layout from the page width, as on the website:
under 700 px the phone layout (tools in a bottom bar), 700 px and wider the
tablet layout (a toolbar on top, tools down the left, Takeoff on the
right). A phone turned sideways gets the tablet layout, which the web build
arranges for a short screen.

## Opening a PDF
- "Open with" and Share from other apps (`ACTION_VIEW` / `ACTION_SEND`,
  `application/pdf`), and the web app's Open buttons, which go to the
  system file picker (`ACTION_OPEN_DOCUMENT`, PDFs only).
- The bytes go to the page in 1.5 MB base64 pieces through
  `QSNativeBridge.openBegin / openChunk / openEnd`, read as a stream, so
  the app itself never holds the whole file.
- Every other file box of the web app (the bid form's spreadsheet, a
  picture, a job file) opens the system picker through `onShowFileChooser`.

## Saving
The bridge catches the web app's downloads and sends the bytes to the app.
- Save PDF of a file Android handed over: written over the original when
  Android gave write access (the file picker, or an app that shares the
  original), with a "Saved" note. If the file came as a copy, or the write
  is refused, it says so and offers **Save to device** or **Share**.
- Everything else (CSV, Excel, job files, reports): **Save to device**
  (`ACTION_CREATE_DOCUMENT`) or **Share** (the system share sheet, through
  the app's own read-only, non-exported `ExportProvider`).

## Printing
Android's web view has no `window.print`, so the web app's Print Preview
(web build w10f and later) makes one print-ready PDF with the desktop's own
planner (the drawing, markups and takeoff kept as lines, at the size and
scale chosen) and hands it over like a download marked for printing
(`exportBegin` with `print: true`, from `<a download data-qs-print>`).
`MainActivity.printPdf` gives that file to Android's print screen
(`PrintManager`, `PdfFileAdapter`): any printer with a print service, or
Save as PDF. No permission is needed. A device without printing is offered
Save to device or Share instead. Older web builds (without the flag) keep
the old Save or Share.

## Not in this first version
- A phone-style layout for a phone on its side (see Layouts).

## Build
    python3 packaging/android/tools/prepare_assets.py
    cd packaging/android
    ./gradlew assembleDebug            # app/build/outputs/apk/debug
    ./gradlew assembleRelease bundleRelease

It needs JDK 17 and the Android SDK (platform 36). The release build is
signed only when these are set (never put a key in the repository):

    QS_ANDROID_KEYSTORE=/path/upload.jks
    QS_ANDROID_KEYSTORE_PASSWORD=...  QS_ANDROID_KEY_ALIAS=...  QS_ANDROID_KEY_PASSWORD=...

`-PqsVersionCode=N` sets the version code (each store upload needs a higher
one).

## Checks
- `node tools/web_check.js` (needs Playwright): the page side in Chromium
  at six Android screen sizes: bridge ready, a PDF handed over opens,
  buttons are 44 px or more, Takeoff shows Calibrate, Save PDF comes back
  as a PDF.
- `tools/emulator_check.sh` on an emulator: the app starts with no
  network permission, a handed-over PDF opens, Save PDF reaches the app.
  Debug builds only have two launch extras for this (`qsOpenSample`,
  `qsTapSavePdf`); a release build ignores them and has no sample PDF.

CI: `.github/workflows/android-build.yml` (branch `android`) does all of
the above on every push and keeps the APKs and the bundle as artifacts. It
uploads to no store.

## Source code (AGPL-3.0)
The About box (the page's "Source code (AGPL-3.0)" link) links to this
build's public tag on Jondou6/quantisheet-source,
`v<version>-android.<version code>`, and to the web build's tag. Push the
tag the build log prints before giving a build to anyone.

## Stores
`STORES.md` has what each store needs and who has to do it.
