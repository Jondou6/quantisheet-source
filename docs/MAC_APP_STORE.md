# QuantiSheet in the Mac App Store

The Mac App Store copy is the same program as the direct-download Mac
app, built by `.github/workflows/macos-appstore.yml` with the App Sandbox
on. The direct-download build (`macos-build.yml`, Developer ID, notarized
DMG) is unchanged.

## What is different in the App Store copy

| Area | Direct download | Mac App Store copy |
| --- | --- | --- |
| Sandbox | Off | On (required) |
| Files | Anything the user can open | Only what the person picks in Open/Save, drops, or opens from the Finder. Each one is kept as a security-scoped bookmark (`app/macstore.py`), so recent files, linked Excel sheets and project folders still open after a restart |
| Safe saves | Temp file beside the file, then swap | Temp file in the app's container, then swap (or copy over, across disks) (`app/safeio.py`) |
| `.bak` before an in-place save | Beside the file | In QuantiSheet's own data folder, `backups/` |
| Updates | Own update check (team copy) | Off: the App Store updates it |
| OCR (Tesseract) and PDF/A via Ghostscript | Uses Homebrew's copy if installed | Off, with a plain message. App Review doesn't allow running programs from outside the app. Follow-up: bundle Tesseract inside the app |
| Safari extension | Included | Left out for the first version (needs a second App ID and profile). Can be added later |
| Chrome/Edge/Brave native-messaging host | Can be installed | Not installed (the sandbox can't write other apps' folders) |
| Settings and data | `~/.quantisheet` | `~/Library/Containers/com.quantisheet.app/Data/.quantisheet` (a fresh start: settings from the direct-download copy are not carried over) |

Entitlements: `packaging/macos/appstore/QuantiSheet.entitlements`
(sandbox, outgoing and incoming network, user-picked files read/write,
app-scoped bookmarks, Downloads read/write, printing, the
`U92FU2PF24.com.quantisheet` App Group). No temporary exceptions.

Info.plist: `ITSAppUsesNonExemptEncryption = NO` (HTTPS, digital
signatures and PDF passwords only, all standard encryption), build number
(`CFBundleVersion`) = the workflow run number, so every upload is higher.

## How the build is tested without Apple certificates

Every run signs a copy ad hoc with the same sandbox entitlements and runs
the smoke test inside the sandbox. Besides the usual checks (libraries,
main window, open a drawing, the separate drawing process, auto rooms,
Generate Set) it checks that the sandbox is really on and enforced,
settings and safe saves work, bookmarks can be made and resolved, the
local server can listen, HTTPS goes out, and no outside program or own
update check is used. The sandbox refusals macOS logged are saved in
the run's logs (`sandbox-denials.txt`).

What CI cannot test, for chief on a real Mac: opening and saving PDFs in
Documents, Desktop, iCloud Drive and a USB drive; reopening a recent file
and a linked Excel sheet after quitting; drag-and-drop from the Finder;
the phone web app over Wi-Fi; printing.

## What Roger does in his Apple developer account (once)

See the thread's checklist; summary:

1. Certificates (developer.apple.com > Certificates): an **Apple
   Distribution** certificate and a **Mac Installer Distribution**
   certificate. Export both from Keychain Access as .p12 with one password.
2. Identifier: the App ID `com.quantisheet.app` should already exist (the
   iPhone/iPad app or the Mac Developer ID build). Turn on **App Groups**
   with `U92FU2PF24.com.quantisheet` if it isn't.
3. Profile: a **Mac App Store Connect** (distribution) provisioning profile
   for `com.quantisheet.app` with the Apple Distribution certificate.
   Download the `.provisionprofile`.
4. App Store Connect: add the **macOS** platform to the QuantiSheet app
   record if it uses `com.quantisheet.app` (otherwise create a new macOS
   app with that bundle ID).
5. GitHub secrets on `Jondou6/quantisheet-source` (Settings > Secrets >
   Actions), each base64 (`base64 -i file | pbcopy`):
   `MAS_APP_CERT_P12_BASE64`, `MAS_INSTALLER_CERT_P12_BASE64`,
   `MAS_CERT_PASSWORD` (plain text), `MAS_PROVISION_PROFILE_BASE64`.
   The App Store Connect API key already used for notarizing
   (`NOTARY_KEY_*`) is reused for validation and upload if its role is
   App Manager or Developer; otherwise add `ASC_KEY_P8_BASE64`,
   `ASC_KEY_ID`, `ASC_ISSUER_ID`.

Then: run the workflow by hand (Actions > Mac App Store build > Run
workflow), first with the upload box unticked (it signs, builds the .pkg
and asks App Store Connect to validate it), then ticked to upload.
Uploading does not submit for review; submitting is a separate click in
App Store Connect, after chief has tested the build.

## Source (AGPL-3.0)

Each run prints the source tag for its build
(`v<version>-macstore.<run>`); chief pushes it as for the other builds.
