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

## 7. Implementation (Dec 4, local mac-port, steps 30-32)

### App Group id (researched, not guessed as a profile requirement)

Use **`U92FU2PF24.com.quantisheet`** (macOS-style: Team ID, dot, name).

Do **not** use `group.U92FU2PF24.com.quantisheet` for this Developer ID
build.

- Apple TN3125, "Inside Code Signing: Provisioning Profiles":
  `com.apple.security.application-groups` is an **unrestricted**
  entitlement on macOS. A Mac app that uses no restricted entitlements
  does not need a provisioning profile.
- Apple Developer Forums (DTS, App Groups on macOS, Feb 2025 change):
  a **macOS-style** group id starts with the Team ID and is granted from
  the signing team without a provisioning profile. An **iOS-style**
  `group.` id is allocated on the developer website and, on macOS 15+,
  is checked against a provisioning profile. Without a profile that
  grants it, access can fail.
- Same conclusion in a shipped Developer ID Safari extension (Rowel):
  group `UFBL3F444A.app.rowel.desktop`, no profile; they refuse `group.`.

**Apple-side for the App Group: nothing to create**, if we stay on the
macOS-style id. No App Group registration, no provisioning profile.

The appex itself is an app extension. It must be sandboxed
(`com.apple.security.app-sandbox`) so Safari will load it. Sandbox is
also unrestricted on macOS (TN3125). Signing the appex with Developer ID
+ hardened runtime + timestamp, then the outer app, is the inside-out
order notarization already accepted for the app (run 47404560449).

If a future signed build is rejected because the App Group or the appex
needs a profile, the fallback Apple-side work would be:

1. developer.apple.com > Certificates, IDs & Profiles > Identifiers:
   App ID `com.quantisheet.app` (already implied by the Developer ID
   certificate team) and App ID `com.quantisheet.app.safari` for the
   extension, with the App Groups capability only if using an iOS-style
   `group.` id.
2. A **Developer ID** provisioning profile for each App ID that lists
   that group. Embed it as `Contents/embedded.provisionprofile` in the
   .app and in the .appex before codesign.

That fallback is **not** required by the sources above for
`U92FU2PF24.com.quantisheet`. UNVERIFIED on a Mac until the runner signs
a build that contains the appex.

### What was written

- `app/safaribridge.py`: listens on
  `~/Library/Group Containers/U92FU2PF24.com.quantisheet/browserhost.sock`
  and feeds each connection to `browserhost.serve()`.
- `app/main.py` (app code): on macOS, after the window's file handler
  exists, starts the bridge. A finished PDF is delivered on the Qt
  thread via a queued signal to the same `take` used for Finder opens.
- Swift handler: App Group constant updated; `sun_path` NUL-terminated;
  one reconnect if the socket drops.
- Entitlements: app and `safari/appex.entitlements.plist` both list the
  group. The appex also has the sandbox.
- Workflow: converter `--bundle-identifier com.quantisheet.app`, prepare
  script replaces the handler and adds the JS shim, built appex copied
  to `Contents/PlugIns/`, bundle id set to `com.quantisheet.app.safari`,
  then signed with the appex entitlements before the outer app.
