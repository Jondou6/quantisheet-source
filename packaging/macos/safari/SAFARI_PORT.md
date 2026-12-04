# Safari Web Extension for "Open in QuantiSheet" (study + design, Dec 4)

Status: study and design only. Nothing built; no macOS/Xcode used. DRAFT.

## 1. What the Chrome add-on does (VERIFIED, read in browser_extension/)

Manifest V3, v1.9.1, background service worker `sw.js` (imports core.js,
direct.js, page.js). Permissions: activeTab, contextMenus, downloads,
nativeMessaging, scripting, storage; optional: webRequest, debugger,
http/https host access.

Features:
1. Toolbar button / right-click "Open (linked) PDF in QuantiSheet": sends
   the PDF to the desktop app.
2. Direct line (direct.js + core.js `Line`): `chrome.runtime.connectNative
   ("com.quantisheet.open")`; the browser starts QuantiSheet.exe as the
   native messaging host; PDF sent in 384 KB base64 pieces. Avoids the
   browser's Save As window.
3. Fallback without the host: browser download + `quantisheet://open?path=`
   link (sw.js uses chrome.downloads.*).
4. "Make this page a PDF": `chrome.debugger` + `Page.printToPDF` (page.js).
5. See which pages are PDFs: optional `webRequest.onHeadersReceived`.
6. View / mark up / measure in the browser: PDF.js viewer (viewer-qs.js,
   takeoff.js, pdfjs/). Takeoff "marks" can be sent with "end".

## 2. Messages exchanged with the host (VERIFIED, app/browserhost.py)

JSON, 4-byte little-endian length prefix (Chrome native messaging framing):

| add-on -> host | host -> add-on |
|---|---|
| {"type":"hello"} | {"ok":true,"version":...} |
| {"type":"begin","name":...} | {"ok":true} |
| {"type":"data","b64":...} | {"ok":true,"got":bytes} |
| {"type":"end"[,"marks":{...}]} | {"ok":true,"path":saved PDF} |
| {"type":"abort"} | {"ok":true} |

The host writes only PDFs (must start with %PDF) into Downloads/QuantiSheet,
then starts QuantiSheet with the file.

## 3. Chrome-only pieces and Safari equivalents (INFERRED from Apple docs,
not tested on Safari)

| Chrome | Safari |
|---|---|
| connectNative + host manifest com.quantisheet.open.json | Not available. `browser.runtime.sendNativeMessage()` goes to the containing app's `SafariWebExtensionHandler` (NSExtensionRequestHandling). Shim: safari-native.js (SafariLine, same ask()/close()). |
| chrome.debugger / Page.printToPDF | Not available in Safari -> hide "Make this page a PDF" on Safari (or use Safari's own Export as PDF). |
| webRequest (optional) | Safari supports webRequest for extensions with limits; optional feature, can be off. |
| downloads API | Safari supports chrome.downloads partially; fallback link quantisheet:// works if the app registers the scheme (Info.plist CFBundleURLTypes, added in quantisheet.spec). |
| MV3 service worker | Safari supports MV3 service workers (Safari 16.4+). LSMinimumSystemVersion 14 has Safari 17. |
| storage.session | Supported in recent Safari; check. |

## 4. Relay design (step 31)

Safari extension JS --sendNativeMessage--> SafariWebExtensionHandler.appex
--Unix socket in App Group container--> QuantiSheet app (Python).

- Swift handler: SafariWebExtensionHandler.swift (draft, uncompiled). It
  forwards each JSON message unchanged with the same 4-byte length framing
  over `<App Group>/browserhost.sock`, keeping one connection open so a
  multi-piece PDF stays one transfer.
- App side (to write): `app/safaribridge.py` - on macOS, listen on that
  socket and feed each connection into `browserhost.serve()` (the existing
  protocol code), so saving to Downloads/QuantiSheet and opening the file
  are unchanged. Needs the socket path of the App Group container:
  `~/Library/Group Containers/group.com.quantisheet/`.
- Alternative if App Group sockets are blocked by the extension sandbox:
  handler saves the PDF into the App Group container and asks macOS to open
  it with QuantiSheet (NSWorkspace, from the containing app). UNVERIFIED.

## 5. Build (step 32)

- `xcrun safari-web-extension-converter browser_extension --macos-only
  --app-name QuantiSheetSafari --bundle-identifier com.quantisheet.safari`
  generates an Xcode project with a containing app + extension target.
  For embedding in QuantiSheet.app, only the .appex is needed; it can be
  copied to QuantiSheet.app/Contents/PlugIns/ before signing.
- Embedding an appex built by the converter inside a PyInstaller bundle is
  UNVERIFIED (code-signing order: appex first, then the app).
- The converter may need the extension's manifest adapted (Safari ignores
  "key"; background service worker ok).

## 6. Signing (step 33)

Safari only loads extensions signed by a team (or with "Allow unsigned
extensions" in Safari's Develop menu, which resets on quit). App Groups
need a Developer ID / provisioning profile. So the Safari extension needs
the same Apple Developer Program membership as the app.
